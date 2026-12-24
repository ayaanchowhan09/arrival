"""Slot quotes and offline (walk-in or POS) orders."""
import math
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, HTTPException
from pydantic import AwareDatetime, BaseModel, Field
from app.core import require_staff
from app.domain.scheduling import earliest_ready
from app.queue import load, lock, record_history, refresh
from app.restaurants import DB, User

router = APIRouter()

class Line(BaseModel):
    item_id: UUID
    quantity: int = Field(ge=1, le=50)
class Quote(BaseModel):
    lines: list[Line] = Field(min_length=1, max_length=20)
    requested_ready_at: AwareDatetime
class Walkin(BaseModel):
    lines: list[Line] = Field(min_length=1, max_length=20)
    key: str = Field(min_length=8, max_length=64)
class Change(BaseModel):
    status: Literal["preparing", "ready", "cancelled"]

def job_specs(conn, rid, lines, require_available=True):
    specs = []
    for line in lines:
        item = conn.execute("SELECT * FROM menu_items WHERE id=%s AND restaurant_id=%s", (line.item_id, rid)).fetchone()
        if not item or (require_available and not item["available"]):
            raise HTTPException(409, "An item is unavailable")
        seconds = item["base_prep_seconds"] * math.ceil(line.quantity / item["batch_size"])
        specs.append((item, line.quantity, seconds))
    return specs

def earliest(conn, rid, specs, requested):
    now = conn.execute("SELECT now() AS n").fetchone()["n"]
    return earliest_ready(load(conn, rid), [(i["station_id"], s) for i, _, s in specs], requested, now)

def add_offline_order(conn, rid, source, external_id, lines):
    """One entry point for manual walk-ins now and POS adapters later. Safe to call twice."""
    lock(conn, rid)
    row = conn.execute("""INSERT INTO offline_orders(restaurant_id,source,external_id,status)
        VALUES (%s,%s,%s,'queued') ON CONFLICT DO NOTHING RETURNING id""", (rid, source, external_id)).fetchone()
    if not row:
        return
    for item, quantity, seconds in job_specs(conn, rid, lines, require_available=False):
        conn.execute("""INSERT INTO preparation_jobs(restaurant_id,station_id,offline_order_id,menu_item_id,
            quantity,duration_seconds,planned_start) VALUES (%s,%s,%s,%s,%s,%s,now())""",
            (rid, item["station_id"], row["id"], item["id"], quantity, seconds))
    refresh(conn, rid)

@router.post("/restaurants/{rid}/quote")
def quote(rid: UUID, q: Quote, user=User, conn=DB):
    now = datetime.now(timezone.utc)
    if q.requested_ready_at > now + timedelta(days=1):
        raise HTTPException(422, "Pick a time within the next 24 hours")
    lock(conn, rid)
    t = earliest(conn, rid, job_specs(conn, rid, q.lines), max(q.requested_ready_at, now))
    return {"feasible": t is not None and t <= q.requested_ready_at + timedelta(seconds=60), "earliest_ready_at": t}

@router.post("/restaurants/{rid}/walkins", status_code=201)
def walkin(rid: UUID, w: Walkin, user=User, conn=DB):
    require_staff(conn, rid, user)
    add_offline_order(conn, rid, "manual", w.key, w.lines)

@router.get("/restaurants/{rid}/walkins")
def walkins(rid: UUID, user=User, conn=DB):
    require_staff(conn, rid, user)
    return conn.execute("""SELECT o.id, o.status, o.source, o.created_at,
        string_agg(j.quantity || ' × ' || i.name, ', ') AS items
        FROM offline_orders o JOIN preparation_jobs j ON j.offline_order_id=o.id JOIN menu_items i ON i.id=j.menu_item_id
        WHERE o.restaurant_id=%s AND o.status IN ('queued','preparing') AND o.created_at > now() - interval '12 hours'
        GROUP BY o.id ORDER BY o.created_at""", (rid,)).fetchall()

@router.post("/restaurants/{rid}/walkins/{wid}/status")
def walkin_status(rid: UUID, wid: UUID, c: Change, user=User, conn=DB):
    require_staff(conn, rid, user)
    lock(conn, rid)
    if not conn.execute("""UPDATE offline_orders SET status=%s WHERE id=%s AND restaurant_id=%s
        AND status IN ('queued','preparing') AND status<>%s RETURNING id""", (c.status, wid, rid, c.status)).fetchone():
        raise HTTPException(409, "Walk-in order cannot change to that status")
    change = {"preparing": "actual_start=now()", "cancelled": "cancelled_at=now()",
              "ready": "actual_start=COALESCE(actual_start,now()), actual_ready=now()"}[c.status]
    conn.execute(f"UPDATE preparation_jobs SET {change} WHERE offline_order_id=%s", (wid,))
    if c.status == "ready":
        record_history(conn, "offline_order_id", wid)
    refresh(conn, rid)
