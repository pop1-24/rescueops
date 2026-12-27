import pytest
from fastapi.testclient import TestClient

from backend.main import app
from test_chat import Fake

PATH = "/api/desk/shipments"


@pytest.fixture
def desk(tmp_path, monkeypatch):
    f = Fake(tmp_path / "operator.db")
    monkeypatch.setenv("SESSION_KEY", f.secret.decode())
    monkeypatch.setenv("TMS_API_KEY", "synthetic")
    monkeypatch.setenv("OPS_PASSWORD", "local-test")
    monkeypatch.setenv("POLL_ENABLED", "false")
    monkeypatch.setenv("DATABASE_PATH", str(f.store.path))
    with TestClient(app) as c:
        app.state.engine = f.engine
        tenant = app.state.tenant
        for key, awb in ((tenant, "a"), ("other", "b")):
            f.store.ingest(key, [dict(awb=awb, ndr_id="n", brand="Store", attempt_no=1,
                attempted_at="2026-12-25T04:00:00Z", customer=dict(phone="9999999999"),
                address=dict(city="Testville", line1="Hidden Lane"), reason_code=f.reason)], None)
        assert c.get(PATH).status_code == 401
        c.auth = ("ops", "local-test")
        assert c.post(PATH+"/a/start").status_code == 403
        c.headers["X-RescueOps"] = "desk"
        yield c


def test_list(desk):
    assert desk.get(PATH).json()["total"] == 1
    assert desk.get(PATH+"/b").status_code == 404
    assert desk.get(PATH+"?page=0").status_code == 422
    assert desk.get(PATH+"?brand=Other").json()["total"] == 0
    assert desk.get(PATH+"?q=a&status=new").json()["total"] == 1
    assert "9999999999" not in desk.get(PATH+"/a").text


def test_operator(desk):
    path = PATH+"/a/"
    assert desk.post(path+"start").json()["status"] == "waiting"
    msg = dict(text="Checking with operations", nonce="operator1")
    assert desk.post(path+"messages", json=msg).status_code == 409
    assert desk.post(path+"takeover").json()["status"] == "ops"
    assert desk.post(path+"messages", json=msg).json()["messages"][-1]["role"] == "operator"
    desk.post(path+"messages", json=msg)
    data = desk.post(path+"messages?customer=true", json=dict(text="Hidden Lane 9999999999", nonce="customer1")).json()
    assert "9999999999" not in str(data)
    assert len(data["messages"]) == 3
    assert data["messages"][-1]["role"] == "customer"
    assert desk.post(path+"messages?customer=true", json=dict(text="STOP", nonce="customer2")).json()["status"] == "blocked"
    assert desk.post(path+"messages", json=msg).status_code == 409


def test_report(desk):
    desk.post(PATH+"/a/start")
    desk.post(PATH+"/a/messages?customer=true", json=dict(text="tomorrow morning", nonce="message1"))
    data = desk.get("/api/desk/reports").json()
    assert data["resolved"] == data["requested"] == data["events"] == 1
    assert data["languages"]["en"]["reattempt"] == 1
    assert data["usage"]["cost"] is None
