"""Razorpay: create order, verify on the server, webhook, refunds."""
import hashlib, hmac, json, logging, os
from uuid import UUID
import httpx
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field
from app.core import require_staff
from app.domain.order_state import check_transition
from app.queue import lock, refresh
from app.restaurants import DB, User

router = APIRouter()
log = logging.getLogger("payments")

def rzp(method, path, body=None):
    key, secret = os.getenv("RAZORPAY_KEY_ID"), os.getenv("RAZORPAY_KEY_SECRET")
    if not key or not secret:
        raise HTTPException(503, "Online payment is not configured")
    try:
        res = httpx.request(method, "https://api.razorpay.com/v1" + path, json=body, auth=(key, secret), timeout=15)
        res.raise_for_status()
    except httpx.HTTPError as e:
        log.error("Razorpay %s %s failed: %s", method, path, e)
        raise HTTPException(502, "Payment service error. Try again.")
    return res.json()

def signed(secret, data, signature):
    return hmac.compare_digest(hmac.new(secret.encode(), data, hashlib.sha256).hexdigest(), signature)

def row(conn, sql, *args):
    return conn.execute(sql, args).fetchone()

def move(conn, order, new):
    check_transition(order["status"], new, "system")
    conn.execute("INSERT INTO order_status_history(order_id,from_status,to_status) VALUES (%s,%s,%s)",
                 (order["id"], order["status"], new))
    conn.execute("UPDATE orders SET status=%s, version=version+1, hold_expires_at=NULL WHERE id=%s", (new, order["id"]))
    order["status"] = new

def refund_if_paid(conn, oid):
    """For cancelled or rejected orders. Safe to repeat: an existing Razorpay refund is reused."""
    order = row(conn, "SELECT * FROM orders WHERE id=%s", oid)
    pay = row(conn, "SELECT * FROM payments WHERE order_id=%s AND status='captured'", oid)
    if not pay or order["status"] not in ("cancelled", "rejected", "refund_pending"):
        return
    if order["status"] != "refund_pending":
        move(conn, order, "refund_pending")
    path = f"/payments/{pay['razorpay_payment_id']}"
    try:
        found = rzp("GET", path + "/refunds")["items"]
        r = found[0] if found else rzp("POST", path + "/refund", {"amount": pay["amount_paise"]})
    except HTTPException:
        return  # stays refund_pending; POST /orders/{id}/sync retries
    status = r["status"] if r["status"] in ("processed", "failed") else "pending"
    conn.execute("""INSERT INTO refunds(payment_id,razorpay_refund_id,idempotency_key,amount_paise,status)
        VALUES (%s,%s,%s,%s,%s) ON CONFLICT (idempotency_key) DO UPDATE SET status=excluded.status""",
        (pay["id"], r["id"], str(oid), pay["amount_paise"], status))
    if status == "processed":
        move(conn, order, "refunded")

def settle(conn, rzp_order_id, payment_id):
    """The only path that marks an order paid. Asks Razorpay, never trusts the caller."""
    pay = row(conn, "SELECT p.*, o.restaurant_id FROM payments p JOIN orders o ON o.id=p.order_id "
              "WHERE razorpay_order_id=%s", rzp_order_id)
    if not pay:
        return
    lock(conn, pay["restaurant_id"])
    if row(conn, "SELECT status FROM payments WHERE id=%s", pay["id"])["status"] == "captured":
        return
    p = rzp("GET", f"/payments/{payment_id}")
    if p["order_id"] != rzp_order_id or p["amount"] != pay["amount_paise"]:
        raise HTTPException(400, "Payment does not match the order")
    if p["status"] == "authorized":
        p = rzp("POST", f"/payments/{payment_id}/capture", {"amount": pay["amount_paise"], "currency": "INR"})
    if p["status"] != "captured":
        return
    conn.execute("UPDATE payments SET status='captured', razorpay_payment_id=%s WHERE id=%s", (payment_id, pay["id"]))
    order = row(conn, "SELECT *, requested_ready_at < now() AS missed FROM orders WHERE id=%s", pay["order_id"])
    if order["status"] == "payment_pending":
        if order["missed"]:  # paid too late to honour
            move(conn, order, "cancelled")
        else:
            move(conn, order, "awaiting_acceptance")
    refund_if_paid(conn, order["id"])
    refresh(conn, pay["restaurant_id"])

def own_order(conn, oid, user):
    order = row(conn, "SELECT * FROM orders WHERE id=%s AND customer_id=%s", oid, user["id"])
    if not order:
        raise HTTPException(404, "Order not found")
    lock(conn, order["restaurant_id"])
    return row(conn, "SELECT *, hold_expires_at < now() AS expired FROM orders WHERE id=%s", oid)

@router.post("/orders/{oid}/pay")
def start(oid: UUID, user=User, conn=DB):
    order = own_order(conn, oid, user)
    if order["status"] != "payment_pending" or order["expired"]:
        raise HTTPException(409, "This order can no longer be paid. Please order again.")
    pay = row(conn, "SELECT * FROM payments WHERE order_id=%s", oid)
    rid = pay["razorpay_order_id"] if pay else None
    if not rid:
        rid = rzp("POST", "/orders", {"amount": order["total_paise"], "currency": "INR", "receipt": str(oid)})["id"]
        conn.execute("INSERT INTO payments(order_id,razorpay_order_id,amount_paise,status) VALUES (%s,%s,%s,'created')",
                     (oid, rid, order["total_paise"]))
    return {"key_id": os.getenv("RAZORPAY_KEY_ID"), "razorpay_order_id": rid, "amount": order["total_paise"]}

class Proof(BaseModel):
    razorpay_payment_id: str = Field(pattern=r"^pay_[A-Za-z0-9]+$")
    razorpay_signature: str = Field(max_length=128)

@router.post("/orders/{oid}/verify")
def verify(oid: UUID, proof: Proof, user=User, conn=DB):
    own_order(conn, oid, user)
    pay = row(conn, "SELECT * FROM payments WHERE order_id=%s", oid)
    data = f"{pay['razorpay_order_id']}|{proof.razorpay_payment_id}".encode() if pay else b""
    if not pay or not signed(os.getenv("RAZORPAY_KEY_SECRET", ""), data, proof.razorpay_signature):
        raise HTTPException(400, "Payment verification failed")
    settle(conn, pay["razorpay_order_id"], proof.razorpay_payment_id)

@router.post("/orders/{oid}/sync")
def sync(oid: UUID, user=User, conn=DB):
    """Recovers a payment if the app closed, and retries a stuck refund."""
    own_order(conn, oid, user)
    pay = row(conn, "SELECT * FROM payments WHERE order_id=%s", oid)
    if pay and pay["status"] != "captured":
        for p in rzp("GET", f"/orders/{pay['razorpay_order_id']}/payments")["items"]:
            if p["status"] in ("authorized", "captured"):
                settle(conn, pay["razorpay_order_id"], p["id"])
                break
    refund_if_paid(conn, oid)

@router.post("/webhooks/razorpay")
async def webhook(request: Request, x_razorpay_signature: str = Header(), x_razorpay_event_id: str = Header(), conn=DB):
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET")
    if not secret:
        raise HTTPException(503, "Webhook secret not configured")
    raw = await request.body()
    if not signed(secret, raw, x_razorpay_signature):
        raise HTTPException(400, "Bad signature")
    event = json.loads(raw)
    if not row(conn, "INSERT INTO webhook_events(provider,event_id,payload,processed_at) VALUES "
               "('razorpay',%s,%s,now()) ON CONFLICT DO NOTHING RETURNING 1", x_razorpay_event_id, raw.decode()):
        return
    if event["event"] in ("payment.captured", "order.paid"):
        p = event["payload"]["payment"]["entity"]
        settle(conn, p["order_id"], p["id"])
    elif event["event"] == "refund.processed":
        pid = event["payload"]["refund"]["entity"]["payment_id"]
        found = row(conn, "SELECT order_id FROM payments WHERE razorpay_payment_id=%s", pid)
        if found:
            refund_if_paid(conn, found["order_id"])

@router.get("/restaurants/{rid}/payments")
def transactions(rid: UUID, user=User, conn=DB):
    require_staff(conn, rid, user)
    return conn.execute("""SELECT p.order_id, p.amount_paise, p.status, p.razorpay_payment_id, f.status AS refund,
        p.created_at FROM payments p JOIN orders o ON o.id=p.order_id LEFT JOIN refunds f ON f.payment_id=p.id
        WHERE o.restaurant_id=%s ORDER BY p.created_at DESC LIMIT 100""", (rid,)).fetchall()
