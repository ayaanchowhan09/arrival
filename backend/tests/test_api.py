"""Needs TEST_DATABASE_URL: an EMPTY THROWAWAY database with both SQL files applied."""
import os, time, uuid
from datetime import datetime, timedelta, timezone
import jwt, pytest
from cryptography.hazmat.primitives.asymmetric import ec

if not os.getenv("TEST_DATABASE_URL"):
    pytest.skip("TEST_DATABASE_URL not set", allow_module_level=True)
os.environ.update(DATABASE_URL=os.environ["TEST_DATABASE_URL"], SUPABASE_URL="https://test.local",
                  ALLOW_PAY_AT_COUNTER="true")
from fastapi.testclient import TestClient
from app import core
from app.main import app

def test_order_flow(monkeypatch):
    key = ec.generate_private_key(ec.SECP256R1())
    monkeypatch.setattr(core, "signing_key", lambda token: key.public_key())
    def auth():
        claims = {"sub": str(uuid.uuid4()), "aud": "authenticated", "iss": "https://test.local/auth/v1",
                  "exp": time.time() + 600}
        return {"Authorization": "Bearer " + jwt.encode(claims, key, algorithm="ES256")}
    c, owner, cust, admin = TestClient(app), auth(), auth(), auth()
    assert c.get("/me", headers={"Authorization": "Bearer junk"}).status_code == 401
    aid = c.get("/me", headers=admin).json()["id"]
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute("UPDATE users SET is_admin=true WHERE id=%s", (aid,))
    def post(path, body, who=owner):
        return c.post(path, json=body, headers=who)
    rid = post("/restaurants", {"name": "Test", "address": "FC Road, Pune", "latitude": 18.5, "longitude": 73.8}).json()["id"]
    base = f"/restaurants/{rid}"
    st = post(base + "/stations", {"name": "Grill", "capacity": 1}).json()["id"]
    cat = post(base + "/categories", {"name": "Rolls"}).json()["id"]
    item = post(base + "/items", {"category_id": cat, "station_id": st, "name": "Shawarma",
                                  "price_paise": 12000, "base_prep_seconds": 600}).json()["id"]
    c.patch(base + "/accepting", json={"value": True}, headers=owner)
    body = {"restaurant_id": rid, "lines": [{"item_id": item, "quantity": 1}], "payment_method": "counter",
            "requested_ready_at": (datetime.now(timezone.utc) + timedelta(minutes=11)).isoformat()}
    order = lambda k, b=body: c.post("/orders", json=b, headers=cust | {"Idempotency-Key": k})
    assert order("key-00001").status_code == 409            # not verified yet
    assert c.post(f"/admin{base}/verify", headers=owner).status_code == 403
    assert c.post(f"/admin{base}/verify", headers=admin).status_code == 200
    first = order("key-00001").json()
    assert order("key-00001").json()["id"] == first["id"]
    assert order("key-00001", body | {"lines": [{"item_id": item, "quantity": 2}]}).status_code == 409
    assert order("key-00002").status_code == 409            # slot already taken
    later = body | {"requested_ready_at": (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()}
    assert order("key-00003", later).json()["late_min"] == 0
    assert c.get(base + "/orders", headers=cust).status_code == 404
    url = f"/orders/{first['id']}/status"
    assert post(url, {"status": "accepted"}, cust).status_code == 404
    for s in ["accepted", "preparing", "ready", "completed"]:
        assert post(url, {"status": s}).status_code == 200
    # Dashboard endpoints
    mine = c.get("/my/restaurants", headers=owner).json()
    assert mine[0]["id"] == rid and mine[0]["items"]
    assert c.get("/admin/restaurants", headers=owner).status_code == 403
    assert len(c.get(base + "/history", headers=owner).json()) == 1
    second = [o for o in c.get(base + "/orders", headers=owner).json()][0]
    extra = f"/orders/{second['id']}/add-time"
    assert post(extra, {"minutes": 5}).status_code == 409   # not accepted yet
    post(f"/orders/{second['id']}/status", {"status": "accepted"})
    assert post(extra, {"minutes": 5}, cust).status_code == 404
    assert post(extra, {"minutes": 5}).status_code == 200
    assert c.get("/dashboard").status_code == 200
    # Walk-ins use the same queue and delay the online order
    w = {"lines": [{"item_id": item, "quantity": 3}], "key": "walkin-0001"}
    assert post(base + "/walkins", w).status_code == 201
    post(base + "/walkins", w)                              # retry must not duplicate
    queue = c.get(base + "/walkins", headers=owner).json()
    assert len(queue) == 1
    assert c.get(base + "/orders", headers=owner).json()[0]["late_min"] >= 5
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        assert conn.execute("SELECT count(*) FROM notifications").fetchone()[0] >= 1
    q = {"lines": w["lines"], "requested_ready_at": datetime.now(timezone.utc).isoformat()}
    assert post(base + "/quote", q, cust).json()["feasible"] is False
    assert post(f"{base}/walkins/{queue[0]['id']}/status", {"status": "ready"}).status_code == 200
    assert c.get(base + "/orders", headers=owner).json()[0]["late_min"] == 0
    history = c.get("/orders", headers=cust).json()
    assert history[0]["restaurant"] == "Test" and history[0]["items"][0]["name"] == "Shawarma"
    # Online payment with a stand-in for Razorpay (the real API is not called)
    import hashlib, hmac
    from app import payments
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_x")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "s3cret")
    def fake(method, path, body=None):
        if path == "/orders": return {"id": "order_1"}
        if path == "/payments/pay_1": return {"order_id": "order_1", "amount": 12000, "status": "captured"}
        if path.endswith("/refunds"): return {"items": []}
        if path.endswith("/refund"): return {"id": "rfnd_1", "status": "processed"}
        raise AssertionError(path)
    monkeypatch.setattr(payments, "rzp", fake)
    online = body | {"payment_method": "online",
                     "requested_ready_at": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()}
    o = order("key-online", online).json()
    assert o["status"] == "payment_pending"
    u = f"/orders/{o['id']}"
    assert c.post(u + "/pay", headers=cust).json()["razorpay_order_id"] == "order_1"
    proof = {"razorpay_payment_id": "pay_1", "razorpay_signature": "bad"}
    assert post(u + "/verify", proof, cust).status_code == 400
    proof["razorpay_signature"] = hmac.new(b"s3cret", b"order_1|pay_1", hashlib.sha256).hexdigest()
    assert post(u + "/verify", proof, cust).status_code == 200
    assert post(u + "/verify", proof, cust).status_code == 200      # repeat is harmless
    mine = lambda: next(x for x in c.get("/orders", headers=cust).json() if x["id"] == o["id"])
    assert mine()["status"] == "awaiting_acceptance"
    assert post(u + "/status", {"status": "rejected"}).status_code == 200
    assert mine()["status"] == "refunded"
    assert c.get(base + "/payments", headers=owner).json()[0]["refund"] == "processed"
    # Notifications: queued by status changes, sent once, dead tokens removed
    from psycopg.rows import dict_row
    from app.notify import send_pending
    assert post("/devices", {"token": "device-token-1"}, cust).status_code == 200
    assert post("/devices", {"token": "dead-token-22"}, cust).status_code == 200
    sent = []
    def fake_send(token, text, order_id):
        if token.startswith("dead"): return False
        sent.append(text)
        return True
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as conn:
        for _ in range(3):
            send_pending(conn, fake_send)
        assert conn.execute("SELECT count(*) AS n FROM device_tokens").fetchone()["n"] == 1
    assert "Test: has your order ready for pickup" in sent and "Test: order was refunded" in sent
    count = len(sent)
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as conn:
        send_pending(conn, fake_send)
    assert len(sent) == count
    # Unanswered orders expire. The requested time is immutable, so insert an old one directly.
    from app.notify import expire_unanswered
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, autocommit=True) as conn:
        old = conn.execute("""INSERT INTO orders(restaurant_id,customer_id,status,total_paise,requested_ready_at,
            estimated_ready_at,idempotency_key,request_hash) SELECT %s, id, 'awaiting_acceptance', 100,
            now()-interval '1 day', now(), 'stale-key', 'h' FROM users LIMIT 1 RETURNING id""", (rid,)).fetchone()["id"]
        expire_unanswered(conn)
        assert conn.execute("SELECT status FROM orders WHERE id=%s", (old,)).fetchone()["status"] == "rejected"
    # A refund that is pending at first completes without the customer doing anything
    from app.notify import check_refunds
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, autocommit=True) as conn:
        conn.execute("UPDATE orders SET status='refund_pending' WHERE id=%s", (o["id"],))
        monkeypatch.setattr(payments, "rzp", lambda *a: {"items": [{"id": "rfnd_1", "status": "processed"}]})
        check_refunds(conn)
    assert mine()["status"] == "refunded"
