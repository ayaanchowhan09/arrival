import hashlib, math, os
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Header, HTTPException
from pydantic import AwareDatetime, BaseModel, Field
from app.core import require_staff
from app.domain.order_state import InvalidTransition, check_transition
from app.payments import refund_if_paid
from app.kitchen import earliest, job_specs
from app.queue import lock, record_history, refresh
from app.restaurants import DB, User

router = APIRouter()

class Line(BaseModel):
    item_id: UUID
    quantity: int = Field(ge=1, le=20)
class NewOrder(BaseModel):
    restaurant_id: UUID
    lines: list[Line] = Field(min_length=1, max_length=20)
    requested_ready_at: AwareDatetime
    payment_method: Literal["online", "counter"] = "online"
class Change(BaseModel):
    status: Literal["accepted", "rejected", "preparing", "ready", "completed", "cancelled"]

def show(o):
    late = (o["estimated_ready_at"] - o["requested_ready_at"]).total_seconds()
    hidden = ("idempotency_key", "request_hash")
    return {k: v for k, v in o.items() if k not in hidden} | {"late_min": max(0, math.ceil(late / 60))}

def get(conn, oid):
    return conn.execute("SELECT * FROM orders WHERE id=%s", (oid,)).fetchone()

@router.post("/orders", status_code=201)
def create(n: NewOrder, idempotency_key: str = Header(min_length=8, max_length=64), user=User, conn=DB):
    digest = hashlib.sha256(n.model_dump_json().encode()).hexdigest()
    lock(conn, f"{user['id']}:{idempotency_key}")
    old = conn.execute("SELECT * FROM orders WHERE customer_id=%s AND idempotency_key=%s",
                       (user["id"], idempotency_key)).fetchone()
    if old:
        if old["request_hash"] != digest:
            raise HTTPException(409, "Idempotency key was used for a different order")
        return show(old)
    counter = n.payment_method == "counter"
    if counter and os.getenv("ALLOW_PAY_AT_COUNTER") != "true":
        raise HTTPException(422, "Pay at counter is disabled")
    if counter and conn.execute("""SELECT count(*) AS n FROM orders WHERE customer_id=%s AND payment_method='counter'
            AND status IN ('awaiting_acceptance','scheduled','preparing','ready')""", (user["id"],)).fetchone()["n"] >= 3:
        raise HTTPException(429, "You have 3 unpaid orders in progress. Collect or cancel one first.")
    now = datetime.now(timezone.utc)
    if not now <= n.requested_ready_at <= now + timedelta(days=1):
        raise HTTPException(422, "Pick a time within the next 24 hours")
    rid = n.restaurant_id
    lock(conn, rid)
    if not conn.execute("SELECT 1 FROM restaurants WHERE id=%s AND verified_at IS NOT NULL AND accepting_orders",
                        (rid,)).fetchone():
        raise HTTPException(409, "Restaurant is not accepting orders")
    items = []
    for line in n.lines:
        item = conn.execute("SELECT * FROM menu_items WHERE id=%s AND restaurant_id=%s AND available",
                            (line.item_id, rid)).fetchone()
        if not item:
            raise HTTPException(409, "An item is unavailable")
        items.append((item, line.quantity))
    fit = earliest(conn, rid, job_specs(conn, rid, n.lines), n.requested_ready_at)
    if fit is None or fit > n.requested_ready_at + timedelta(seconds=60):
        ist = timezone(timedelta(hours=5, minutes=30))
        raise HTTPException(409, f"Earliest possible time is {fit.astimezone(ist):%I:%M %p}" if fit else "Kitchen is full")
    total = sum(i["price_paise"] * q for i, q in items)
    order = conn.execute("""INSERT INTO orders(restaurant_id,customer_id,status,total_paise,requested_ready_at,
        estimated_ready_at,hold_expires_at,idempotency_key,request_hash,payment_method)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (rid, user["id"], "awaiting_acceptance" if counter else "payment_pending", total,
         n.requested_ready_at, n.requested_ready_at, None if counter else now + timedelta(minutes=10),
         idempotency_key, digest, n.payment_method)).fetchone()
    for i, q in items:
        conn.execute("""INSERT INTO order_items(order_id,restaurant_id,menu_item_id,name,unit_price_paise,quantity)
            VALUES (%s,%s,%s,%s,%s,%s)""", (order["id"], rid, i["id"], i["name"], i["price_paise"], q))
        seconds = i["base_prep_seconds"] * math.ceil(q / i["batch_size"])
        conn.execute("""INSERT INTO preparation_jobs(restaurant_id,station_id,order_id,menu_item_id,quantity,
            duration_seconds,planned_start) VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (rid, i["station_id"], order["id"], i["id"], q, seconds,
             n.requested_ready_at - timedelta(seconds=seconds)))
    refresh(conn, rid)
    return show(get(conn, order["id"]))

@router.get("/orders")
def mine(user=User, conn=DB):
    rows = conn.execute("SELECT * FROM orders WHERE customer_id=%s ORDER BY created_at DESC LIMIT 50", (user["id"],))
    rows = rows.fetchall()
    for o in rows:
        o["items"] = conn.execute("SELECT name,quantity FROM order_items WHERE order_id=%s", (o["id"],)).fetchall()
        o["restaurant"] = conn.execute("SELECT name FROM restaurants WHERE id=%s", (o["restaurant_id"],)).fetchone()["name"]
    return [show(o) for o in rows]

@router.get("/restaurants/{rid}/orders")
def board(rid: UUID, user=User, conn=DB):
    require_staff(conn, rid, user)
    lock(conn, rid)
    refresh(conn, rid)
    rows = conn.execute("""SELECT * FROM orders WHERE restaurant_id=%s AND status IN
        ('awaiting_acceptance','scheduled','preparing','ready') ORDER BY requested_ready_at""", (rid,)).fetchall()
    for o in rows:
        o["items"] = conn.execute("SELECT name,quantity FROM order_items WHERE order_id=%s", (o["id"],)).fetchall()
    return [show(o) for o in rows]

@router.post("/orders/{oid}/status")
def change(oid: UUID, c: Change, user=User, conn=DB):
    order = get(conn, oid)
    if not order:
        raise HTTPException(404, "Order not found")
    rid = order["restaurant_id"]
    lock(conn, rid)
    order = get(conn, oid)
    if order["customer_id"] == user["id"] and c.status == "cancelled":
        actor = "customer"
    else:
        require_staff(conn, rid, user)
        actor = "restaurant"
    try:
        check_transition(order["status"], c.status, actor)
        steps = [(c.status, user["id"])]
        if c.status == "accepted":
            check_transition("accepted", "scheduled", "system")
            steps.append(("scheduled", None))
    except InvalidTransition as e:
        raise HTTPException(409, str(e))
    previous = order["status"]
    for status, who in steps:
        conn.execute("INSERT INTO order_status_history(order_id,from_status,to_status,actor_id) VALUES (%s,%s,%s,%s)",
                     (oid, previous, status, who))
        previous = status
    conn.execute("UPDATE orders SET status=%s, version=version+1 WHERE id=%s", (previous, oid))
    column = {"preparing": "actual_start", "ready": "actual_ready",
              "cancelled": "cancelled_at", "rejected": "cancelled_at"}.get(c.status)
    if column:  # column comes from the fixed map above
        conn.execute(f"UPDATE preparation_jobs SET {column}=now() WHERE order_id=%s", (oid,))
    if c.status == "ready":
        record_history(conn, "order_id", oid)
    if c.status in ("cancelled", "rejected"):
        refund_if_paid(conn, oid)
    refresh(conn, rid)
    return show(get(conn, oid))
