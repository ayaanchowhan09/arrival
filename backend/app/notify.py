"""Device registration, FCM sending and the background worker."""
import logging, os, threading
import httpx, psycopg
from psycopg.rows import dict_row
from fastapi import APIRouter
from pydantic import BaseModel, Field
from app.payments import move, refund_if_paid
from app.queue import lock, refresh
from app.restaurants import DB, User

router = APIRouter()
log = logging.getLogger("notify")

class Device(BaseModel):
    token: str = Field(min_length=10, max_length=4096)

@router.post("/devices")
def register(d: Device, user=User, conn=DB):
    conn.execute("""INSERT INTO device_tokens(token,user_id) VALUES (%s,%s)
        ON CONFLICT (token) DO UPDATE SET user_id=excluded.user_id, updated_at=now()""", (d.token, user["id"]))

@router.post("/devices/remove")
def remove(d: Device, user=User, conn=DB):
    conn.execute("DELETE FROM device_tokens WHERE token=%s AND user_id=%s", (d.token, user["id"]))

def fcm_sender(key_file):
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account
    creds = service_account.Credentials.from_service_account_file(
        key_file, scopes=["https://www.googleapis.com/auth/firebase.messaging"])
    url = f"https://fcm.googleapis.com/v1/projects/{creds.project_id}/messages:send"
    def send(token, body, order_id):
        """True: delivered to FCM. False: token is dead. Raises on a temporary failure."""
        if not creds.valid:
            creds.refresh(Request())
        res = httpx.post(url, headers={"Authorization": f"Bearer {creds.token}"}, timeout=10, json={"message": {
            "token": token, "notification": {"title": "Arrival", "body": body},
            "data": {"order_id": order_id}, "android": {"priority": "HIGH"}}})
        if res.status_code == 404:
            return False
        res.raise_for_status()
        return True
    return send

def send_pending(conn, send):
    """Sends unsent notifications under 10 minutes old; failures retry on the next pass."""
    rows = conn.execute("""SELECT * FROM notifications WHERE sent_at IS NULL AND created_at > now() - interval '10 minutes'
        ORDER BY created_at LIMIT 20 FOR UPDATE SKIP LOCKED""").fetchall()
    for n in rows:
        tokens = conn.execute("SELECT token FROM device_tokens WHERE user_id=%s", (n["user_id"],)).fetchall()
        delivered = False
        for t in tokens:
            try:
                if send(t["token"], n["body"], str(n["order_id"])):
                    delivered = True
                else:
                    conn.execute("DELETE FROM device_tokens WHERE token=%s", (t["token"],))
            except Exception as e:
                log.warning("Push failed: %s", e)
        if delivered:
            conn.execute("UPDATE notifications SET sent_at=now() WHERE id=%s", (n["id"],))

def expire_unanswered(conn):
    """An order the outlet never answered is rejected 30 minutes after pickup time, and refunded."""
    stale = """status='awaiting_acceptance' AND requested_ready_at < now() - interval '30 minutes'"""
    for o in conn.execute(f"SELECT id, restaurant_id FROM orders WHERE {stale}").fetchall():
        with conn.transaction():
            lock(conn, o["restaurant_id"])
            order = conn.execute(f"SELECT * FROM orders WHERE id=%s AND {stale}", (o["id"],)).fetchone()
            if order:
                move(conn, order, "rejected")
                conn.execute("UPDATE preparation_jobs SET cancelled_at=now() WHERE order_id=%s", (o["id"],))
                refund_if_paid(conn, o["id"])

def check_refunds(conn):
    """Razorpay may finish a refund later; ask again until it does."""
    for o in conn.execute("SELECT id, restaurant_id FROM orders WHERE status='refund_pending'").fetchall():
        with conn.transaction():
            lock(conn, o["restaurant_id"])
            refund_if_paid(conn, o["id"])

def monitor(conn):
    """Delay prediction: recompute every restaurant that has live orders."""
    live = conn.execute("""SELECT DISTINCT restaurant_id AS id FROM orders
        WHERE status IN ('awaiting_acceptance','scheduled','preparing')""").fetchall()
    for r in live:
        with conn.transaction():
            lock(conn, r["id"])
            refresh(conn, r["id"])

def run(stop):
    key_file = os.getenv("FIREBASE_KEY_FILE")
    send = None
    if key_file and os.path.isfile(key_file):
        send = fcm_sender(key_file)
    else:
        log.warning("Push disabled: FIREBASE_KEY_FILE is missing or wrong")
    tick = 0
    while not stop.wait(3):
        try:
            with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, autocommit=True) as conn:
                if tick % 5 == 0:  # about every 15 seconds
                    check_refunds(conn)
                if tick % 20 == 0:
                    expire_unanswered(conn)
                    monitor(conn)
                if send:
                    with conn.transaction():
                        send_pending(conn, send)
        except Exception:
            log.exception("Background worker error")
        tick += 1

def start():
    stop = threading.Event()
    threading.Thread(target=run, args=(stop,), daemon=True).start()
    return stop
