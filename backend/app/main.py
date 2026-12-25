import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app import dashboard, notify, payments, kitchen, orders, restaurants

logging.basicConfig(level=logging.INFO)
@asynccontextmanager
async def lifespan(app):
    stop = notify.start()
    yield
    stop.set()

app = FastAPI(title="Arrival API", lifespan=lifespan)
app.include_router(notify.router)
app.include_router(restaurants.router)
app.include_router(orders.router)
app.include_router(dashboard.router)
app.include_router(payments.router)
app.include_router(kitchen.router)
