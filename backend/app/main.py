import logging
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.security import protect
from app.restaurants import DB
from app import dashboard, notify, payments, kitchen, orders, restaurants

logging.basicConfig(level=logging.INFO)
@asynccontextmanager
async def lifespan(app):
    stop = notify.start()
    yield
    stop.set()

production = os.getenv("ENV") == "production"
app = FastAPI(title="Arrival API", lifespan=lifespan, docs_url=None if production else "/docs",
              redoc_url=None, openapi_url=None if production else "/openapi.json")
app.middleware("http")(protect)

@app.get("/health")
def health(conn=DB):
    conn.execute("SELECT 1")
    return {"ok": True}

app.include_router(notify.router)
app.include_router(restaurants.router)
app.include_router(orders.router)
app.include_router(dashboard.router)
app.include_router(payments.router)
app.include_router(kitchen.router)
