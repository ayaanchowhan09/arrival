import os, time
os.environ["DB_PATH"] = ":memory:"
from fastapi.testclient import TestClient
from main import app
c = TestClient(app)

def test_flow():
    cust, shop = {"x-token": "t" * 32}, {"x-key": "1111"}
    body = {"outlet_id": 1, "lines": [{"item_id": 1, "qty": 2}], "requested": int(time.time()) + 600, "key": "abcdefgh"}
    a = c.post("/api/orders", json=body, headers=cust).json()
    assert a["bill"] == "SHW-0001" and a["total"] == 240
    assert c.post("/api/orders", json=body, headers=cust).json()["id"] == a["id"]
    other = body | {"outlet_id": 2, "lines": [{"item_id": 3, "qty": 1}], "key": "ijklmnop"}
    assert c.post("/api/orders", json=other, headers=cust).json()["bill"] == "LAS-0001"
    assert c.get("/api/outlet/1", headers={"x-key": "2222"}).status_code == 401
    for s in ["accepted", "preparing", "ready", "completed"]:
        assert c.post(f"/api/outlet/1/order/{a['id']}/{s}", headers=shop).status_code == 200
    assert c.get("/api/outlet/1", headers=shop).json()["sales"] == 240

def test_walkins_delay_online_orders():
    shop = {"x-key": "1111"}
    for i in range(2):
        c.post("/api/outlet/1/walkin", headers=shop, json={"outlet_id": 1, "lines": [{"item_id": 1, "qty": 10}], "requested": 0, "key": f"walkin-{i}"})
    late = c.post("/api/orders", headers={"x-token": "u" * 32}, json={"outlet_id": 1, "lines": [{"item_id": 1, "qty": 1}], "requested": int(time.time()) + 300, "key": "latecheck"}).json()
    assert late["late_min"] >= 25
