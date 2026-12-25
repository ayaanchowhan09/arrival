from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from psycopg.errors import ForeignKeyViolation
from app.core import current_user, db, require_staff

router = APIRouter()
DB = Depends(db, scope="function")  # commit before the response is sent
User = Depends(current_user)

class Restaurant(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    address: str = Field(min_length=5, max_length=300)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    cuisines: list[str] = Field(default=[], max_length=10)
class Station(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    capacity: int = Field(ge=1, le=50)
class Category(BaseModel):
    name: str = Field(min_length=1, max_length=50)
class Item(BaseModel):
    category_id: UUID
    station_id: UUID
    name: str = Field(min_length=1, max_length=80)
    price_paise: int = Field(ge=100, le=10_000_000)
    base_prep_seconds: int = Field(ge=10, le=14400)
    batch_size: int = Field(default=1, ge=1, le=100)
class Toggle(BaseModel):
    value: bool

@router.get("/me")
def me(user=User):
    return user

@router.post("/restaurants", status_code=201)
def register(r: Restaurant, user=User, conn=DB):
    if conn.execute("SELECT count(*) AS n FROM restaurant_staff WHERE user_id=%s", (user["id"],)).fetchone()["n"] >= 5:
        raise HTTPException(429, "Restaurant limit reached")
    row = conn.execute("""INSERT INTO restaurants(name,address,latitude,longitude,cuisines)
        VALUES (%s,%s,%s,%s,%s) RETURNING *""", (r.name, r.address, r.latitude, r.longitude, r.cuisines)).fetchone()
    conn.execute("INSERT INTO restaurant_staff VALUES (%s,%s,'owner')", (row["id"], user["id"]))
    return row

@router.post("/admin/restaurants/{rid}/verify")
def verify(rid: UUID, user=User, conn=DB):
    if not user["is_admin"]:
        raise HTTPException(403, "Admins only")
    if not conn.execute("UPDATE restaurants SET verified_at=now() WHERE id=%s RETURNING id", (rid,)).fetchone():
        raise HTTPException(404, "Restaurant not found")

@router.get("/restaurants")
def discover(cuisine: str | None = None, q: str = "", conn=DB):
    return conn.execute("""SELECT id,name,address,latitude,longitude,cuisines,accepting_orders FROM restaurants
        WHERE verified_at IS NOT NULL AND name ILIKE %s AND (%s::text IS NULL OR %s = ANY(cuisines))
        ORDER BY name LIMIT 50""", (f"%{q}%", cuisine, cuisine)).fetchall()

@router.get("/restaurants/{rid}/menu")
def menu(rid: UUID, conn=DB):
    return conn.execute("""SELECT i.id,i.name,i.price_paise,i.available,c.name AS category
        FROM menu_items i JOIN menu_categories c ON c.id=i.category_id
        JOIN restaurants r ON r.id=i.restaurant_id
        WHERE r.id=%s AND r.verified_at IS NOT NULL ORDER BY c.position,i.name""", (rid,)).fetchall()

@router.post("/restaurants/{rid}/stations", status_code=201)
def add_station(rid: UUID, s: Station, user=User, conn=DB):
    require_staff(conn, rid, user)
    return conn.execute("INSERT INTO kitchen_stations(restaurant_id,name,capacity) VALUES (%s,%s,%s) RETURNING *",
                        (rid, s.name, s.capacity)).fetchone()

@router.post("/restaurants/{rid}/categories", status_code=201)
def add_category(rid: UUID, c: Category, user=User, conn=DB):
    require_staff(conn, rid, user)
    return conn.execute("INSERT INTO menu_categories(restaurant_id,name) VALUES (%s,%s) RETURNING *",
                        (rid, c.name)).fetchone()

@router.post("/restaurants/{rid}/items", status_code=201)
def add_item(rid: UUID, i: Item, user=User, conn=DB):
    require_staff(conn, rid, user)
    try:
        return conn.execute("""INSERT INTO menu_items(restaurant_id,category_id,station_id,name,price_paise,
            base_prep_seconds,batch_size) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (rid, i.category_id, i.station_id, i.name, i.price_paise, i.base_prep_seconds, i.batch_size)).fetchone()
    except ForeignKeyViolation:
        raise HTTPException(422, "Category or station does not belong to this restaurant")

@router.patch("/restaurants/{rid}/items/{item_id}")
def availability(rid: UUID, item_id: UUID, t: Toggle, user=User, conn=DB):
    require_staff(conn, rid, user)
    if not conn.execute("UPDATE menu_items SET available=%s WHERE id=%s AND restaurant_id=%s RETURNING id",
                        (t.value, item_id, rid)).fetchone():
        raise HTTPException(404, "Item not found")

@router.patch("/restaurants/{rid}/accepting")
def accepting(rid: UUID, t: Toggle, user=User, conn=DB):
    require_staff(conn, rid, user)
    conn.execute("UPDATE restaurants SET accepting_orders=%s WHERE id=%s", (t.value, rid))
