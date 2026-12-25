from fastapi.testclient import TestClient
from app.main import app

def test_headers_limits(monkeypatch):
    c = TestClient(app)
    who = {"x-forwarded-for": "10.9.9.9"}
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "3")
    from app import security
    security.hits.clear()
    codes = [c.get("/dashboard", headers=who).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    other = c.get("/dashboard", headers={"x-forwarded-for": "10.1.1.1"})
    assert other.status_code == 200 and other.headers["x-frame-options"] == "DENY"
    assert c.post("/orders", content=b"x" * 200_000).status_code == 413
    security.hits.clear()
