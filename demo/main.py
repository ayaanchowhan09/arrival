"""Arrival demo: FastAPI + SQLite. Pay at counter only; PIN auth is demo-grade."""
import json, math, os, secrets, sqlite3, sys, time
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))
from app.domain.order_state import InvalidTransition, check_transition

ADMIN_KEY = os.getenv("ADMIN_KEY", "admin123")
ACTIVE = ("awaiting_acceptance", "scheduled", "preparing")
db = sqlite3.connect(os.getenv("DB_PATH", "demo.db"), check_same_thread=False, isolation_level=None)
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS outlets(id INTEGER PRIMARY KEY, name TEXT, code TEXT UNIQUE, pin TEXT,
 capacity INT, open INT DEFAULT 1, approved INT DEFAULT 1, next_bill INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, outlet_id INT, name TEXT, price INT, prep INT, available INT DEFAULT 1);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, outlet_id INT, token TEXT, key TEXT, bill TEXT,
 lines TEXT, total INT, secs INT, requested INT, status TEXT, started INT, walkin INT DEFAULT 0,
 UNIQUE(token,key));""")

def q(sql, *a): return [dict(r) for r in db.execute(sql, a)]
def one(sql, *a):
    r = q(sql, *a)
    if not r: raise HTTPException(404, "Not found")
    return r[0]

if not q("SELECT 1 FROM outlets"):
    for name, code, pin, items in [
        ("Shawarma Point", "SHW", "1111", [("Chicken shawarma", 120, 3), ("Paneer shawarma", 100, 3)]),
        ("Lassi House", "LAS", "2222", [("Sweet lassi", 60, 2), ("Mango lassi", 80, 2)])]:
        oid = db.execute("INSERT INTO outlets(name,code,pin,capacity) VALUES(?,?,?,2)", (name, code, pin)).lastrowid
        for n, p, m in items:
            db.execute("INSERT INTO items(outlet_id,name,price,prep) VALUES(?,?,?,?)", (oid, n, p, m * 60))

def plan(orders, capacity, now):
    """Queue simulation over `capacity` slots. Returns {order id: estimated ready epoch}."""
    slots, ready = [now] * capacity, {}
    for o in sorted(orders, key=lambda o: (o["status"] != "preparing", o["requested"] - o["secs"], o["id"])):
        i = slots.index(min(slots))
        if o["status"] == "preparing":
            end = max(now, o["started"] + o["secs"])
        else:
            end = max(slots[i], o["requested"] - o["secs"]) + o["secs"]
        slots[i] = ready[o["id"]] = end
    return ready

def view(outlet_id, rows):
    cap = one("SELECT capacity FROM outlets WHERE id=?", outlet_id)["capacity"]
    act = q(f"SELECT * FROM orders WHERE outlet_id=? AND status IN {ACTIVE}", outlet_id)
    eta = plan(act, cap, int(time.time()))
    return [{k: v for k, v in o.items() if k not in ("token", "key")} | {
        "lines": json.loads(o["lines"]), "eta": eta.get(o["id"]),
        "late_min": max(0, math.ceil((eta.get(o["id"], 0) - o["requested"]) / 60))} for o in rows]

class Line(BaseModel):
    item_id: int
    qty: int = Field(ge=1, le=20)
class NewOrder(BaseModel):
    outlet_id: int
    lines: list[Line] = Field(min_length=1, max_length=20)
    requested: int
    key: str = Field(min_length=8, max_length=64)

def create(o: NewOrder, token, walkin=False):
    old = q("SELECT * FROM orders WHERE token=? AND key=?", token, o.key)
    if old: return view(old[0]["outlet_id"], old)[0]
    out = one("SELECT * FROM outlets WHERE id=?", o.outlet_id)
    if not walkin and not (out["open"] and out["approved"]): raise HTTPException(409, "Outlet is closed")
    now = int(time.time())
    if not walkin and not now - 60 <= o.requested <= now + 86400:
        raise HTTPException(422, "Pick a time within the next 24 hours")
    lines, total, secs = [], 0, 0
    for l in o.lines:
        it = one("SELECT * FROM items WHERE id=? AND outlet_id=?", l.item_id, o.outlet_id)
        if not it["available"]: raise HTTPException(409, f"{it['name']} is sold out")
        lines.append({"name": it["name"], "qty": l.qty, "price": it["price"]})
        total += it["price"] * l.qty
        secs += it["prep"] * l.qty
    bill = f"{out['code']}-{out['next_bill']:04d}"
    db.execute("UPDATE outlets SET next_bill=next_bill+1 WHERE id=?", (o.outlet_id,))
    oid = db.execute("INSERT INTO orders(outlet_id,token,key,bill,lines,total,secs,requested,status,walkin) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (o.outlet_id, token, o.key, bill, json.dumps(lines), total, secs, o.requested,
         "scheduled" if walkin else "awaiting_acceptance", int(walkin))).lastrowid
    return view(o.outlet_id, q("SELECT * FROM orders WHERE id=?", oid))[0]

def move(order, status, actor):
    try: check_transition(order["status"], status, actor)
    except InvalidTransition as e: raise HTTPException(409, str(e))
    db.execute("UPDATE orders SET status=?, started=CASE WHEN ?='preparing' THEN ? ELSE started END WHERE id=?",
               (status, status, int(time.time()), order["id"]))

app = FastAPI(title="Arrival demo")
# Handlers are async with no awaits, so requests run one at a time on this single process.

def staff(oid, pin):
    if not secrets.compare_digest(one("SELECT pin FROM outlets WHERE id=?", oid)["pin"], pin):
        raise HTTPException(401, "Wrong outlet PIN")
def admin(key):
    if not secrets.compare_digest(key, ADMIN_KEY): raise HTTPException(401, "Wrong admin key")

@app.get("/")
async def page(): return FileResponse(Path(__file__).with_name("index.html"))

@app.get("/api/outlets")
async def outlets():
    return [o | {"items": q("SELECT * FROM items WHERE outlet_id=?", o["id"])}
            for o in q("SELECT id,name,open,approved FROM outlets")]

@app.post("/api/orders")
async def place(o: NewOrder, x_token: str = Header(min_length=16)): return create(o, x_token)

@app.get("/api/orders")
async def mine(x_token: str = Header(min_length=16)):
    return [view(o["outlet_id"], [o])[0] for o in q("SELECT * FROM orders WHERE token=? ORDER BY id DESC LIMIT 10", x_token)]

@app.post("/api/orders/{oid}/cancel")
async def cancel(oid: int, x_token: str = Header()):
    move(one("SELECT * FROM orders WHERE id=? AND token=?", oid, x_token), "cancelled", "customer")

@app.get("/api/outlet/{oid}")
async def board(oid: int, x_key: str = Header()):
    staff(oid, x_key)
    rows = q("SELECT * FROM orders WHERE outlet_id=? ORDER BY requested", oid)
    return {"outlet": one("SELECT id,name,open FROM outlets WHERE id=?", oid),
            "items": q("SELECT * FROM items WHERE outlet_id=?", oid),
            "sales": sum(o["total"] for o in rows if o["status"] == "completed"),
            "orders": view(oid, [o for o in rows if o["status"] in ACTIVE + ("ready",)])}

@app.post("/api/outlet/{oid}/order/{order_id}/{status}")
async def advance(oid: int, order_id: int, status: str, x_key: str = Header()):
    staff(oid, x_key)
    o = one("SELECT * FROM orders WHERE id=? AND outlet_id=?", order_id, oid)
    if status == "accepted":
        move(o, "accepted", "restaurant")
        move(o | {"status": "accepted"}, "scheduled", "system")
    else: move(o, status, "restaurant")

@app.post("/api/outlet/{oid}/walkin")
async def walkin(oid: int, o: NewOrder, x_key: str = Header()):
    staff(oid, x_key)
    o.outlet_id, o.requested = oid, int(time.time())
    return create(o, f"walkin-{oid}", True)

@app.post("/api/outlet/{oid}/toggle")
async def toggle(oid: int, x_key: str = Header(), item: int = 0):
    staff(oid, x_key)
    if item: db.execute("UPDATE items SET available=1-available WHERE id=? AND outlet_id=?", (item, oid))
    else: db.execute("UPDATE outlets SET open=1-open WHERE id=?", (oid,))

class Item(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    price: int = Field(ge=1, le=100000)
    minutes: int = Field(ge=1, le=240)
@app.post("/api/outlet/{oid}/items")
async def add_item(oid: int, i: Item, x_key: str = Header()):
    staff(oid, x_key)
    db.execute("INSERT INTO items(outlet_id,name,price,prep) VALUES(?,?,?,?)", (oid, i.name, i.price, i.minutes * 60))

@app.get("/api/admin")
async def overview(x_key: str = Header()):
    admin(x_key)
    return q("""SELECT o.id,o.name,o.code,o.pin,o.approved,COUNT(r.id) orders,
      COALESCE(SUM(CASE WHEN r.status='completed' THEN r.total END),0) sales
      FROM outlets o LEFT JOIN orders r ON r.outlet_id=o.id GROUP BY o.id""")

class Outlet(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    code: str = Field(pattern="^[A-Z]{3}$")
    capacity: int = Field(ge=1, le=50)
@app.post("/api/admin/outlets")
async def add_outlet(o: Outlet, x_key: str = Header()):
    admin(x_key)
    try: db.execute("INSERT INTO outlets(name,code,pin,capacity) VALUES(?,?,?,?)",
                    (o.name, o.code, f"{secrets.randbelow(10**6):06d}", o.capacity))
    except sqlite3.IntegrityError: raise HTTPException(409, "Bill code already used")

@app.post("/api/admin/outlets/{oid}/toggle")
async def approve(oid: int, x_key: str = Header()):
    admin(x_key)
    db.execute("UPDATE outlets SET approved=1-approved WHERE id=?", (oid,))
