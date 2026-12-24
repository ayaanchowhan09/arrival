import logging
from fastapi import FastAPI
from app import dashboard, payments, kitchen, orders, restaurants

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="Arrival API")
app.include_router(restaurants.router)
app.include_router(orders.router)
app.include_router(dashboard.router)
app.include_router(payments.router)
app.include_router(kitchen.router)
