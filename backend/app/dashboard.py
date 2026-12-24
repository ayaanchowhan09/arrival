"""Dashboard page and the extra endpoints it needs."""
import os
from pathlib import Path
from uuid import UUID
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from app.core import require_staff
from app.queue import lock, refresh
from app.restaurants import DB, User

router = APIRouter()

@router.get("/dashboard", include_in_schema=False)
def page():
    return FileResponse(Path(__file__).parent / "static" / "dashboard.html")

@router.get("/config")
def config():  # both values are safe to expose in a browser
    return {"url": os.environ["SUPABASE_URL"].rstrip("/"), "key": os.environ["SUPABASE_PUBLISHABLE_KEY"]}

@router.get("/my/restaurants")
def my_restaurants(user=User, conn=DB):
    rows = conn.execute("""SELECT r.* FROM restaurants r JOIN restaurant_staff s ON s.restaurant_id=r.id
        WHERE s.user_id=%s ORDER BY r.created_at""", (user["id"],)).fetchall()
    for r in rows:
        for name, table in (("stations", "kitchen_stations"), ("categories", "menu_categories"), ("items", "menu_items")):
            r[name] = conn.execute(f"SELECT * FROM {table} WHERE restaurant_id=%s ORDER BY name", (r["id"],)).fetchall()
    return rows

@router.get("/admin/restaurants")
def pending(user=User, conn=DB):
    if not user["is_admin"]:
        raise HTTPException(403, "Admins only")
    return conn.execute("SELECT id,name,address FROM restaurants WHERE verified_at IS NULL").fetchall()

@router.get("/restaurants/{rid}/history")
def history(rid: UUID, user=User, conn=DB):
    require_staff(conn, rid, user)
    return conn.execute("""SELECT id,status,total_paise,requested_ready_at FROM orders WHERE restaurant_id=%s
        AND status IN ('completed','rejected','cancelled','refund_pending','refunded') ORDER BY created_at DESC LIMIT 30""", (rid,)).fetchall()

class Extra(BaseModel):
    minutes: int = Field(ge=1, le=60)

@router.post("/orders/{oid}/add-time")
def add_time(oid: UUID, e: Extra, user=User, conn=DB):
    order = conn.execute("SELECT restaurant_id FROM orders WHERE id=%s", (oid,)).fetchone()
    if not order:
        raise HTTPException(404, "Order not found")
    rid = order["restaurant_id"]
    require_staff(conn, rid, user)
    lock(conn, rid)
    if not conn.execute("""UPDATE preparation_jobs j SET duration_seconds=duration_seconds+%s FROM orders o
        WHERE o.id=j.order_id AND o.id=%s AND o.status IN ('scheduled','preparing')
        AND j.actual_ready IS NULL RETURNING j.id""", (e.minutes * 60, oid)).fetchone():
        raise HTTPException(409, "Time can only be added before the order is ready")
    refresh(conn, rid)
