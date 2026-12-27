import json
from datetime import datetime
from email.utils import formatdate

import httpx
import pytest

from backend.db import Store
from backend.tms import IST, Rejected, TMS, TmsError


class Clock:
    now = datetime(2026, 12, 25, 10, tzinfo=IST).timestamp()

    def sleep(self, delay):
        self.now += delay


@pytest.fixture
def factory(tmp_path):
    clients = []
    clock = Clock()

    def create(handler, key="private-test"):
        client = TMS(Store(tmp_path / "test.db"), key, httpx.MockTransport(handler),
                     lambda: clock.now, clock.sleep)
        clients.append(client)
        return client
    yield create
    for client in clients:
        client.close()


def ok(**data):
    return httpx.Response(200, json=data)


def test_feed_restart_duplicate(factory):
    pages = []

    def feed(req):
        assert req.headers["authorization"] == "Bearer private-test"
        assert req.url.params["per_page"] == "50"
        page = int(req.url.params["page"])
        pages.append(page)
        return ok(data=[{"ndr_id": "one", "awb": "a"}], next_page=2 if page == 1 else None)

    factory(feed).poll(lambda: len(pages) == 1)
    c = factory(feed)
    c.poll()
    c.poll()
    assert pages == [1, 2, 1, 2]
    assert len(c.store.timeline(c.tenant, "a")) == 1
    with c.store.transaction() as db:
        assert db.execute("SELECT count(*) FROM events").fetchone()[0] == 1


def test_shared_window(factory):
    times = []
    def handler(req):
        times.append(c.clock())
        return ok(data=[], next_page=None)
    c = factory(handler)
    for _ in range(30):
        c.page()
    factory(handler, "different").page()
    factory(handler).page()
    assert times[30] == times[0]
    assert times[31] - times[0] >= 60


@pytest.mark.parametrize("as_date", [True, False])
def test_throttled_write(factory, as_date):
    calls = []
    def handler(req):
        calls.append((c.clock(), req.headers["idempotency-key"], req.content))
        if len(calls) == 1:
            wait = formatdate(c.clock() + 12, usegmt=True) if as_date else "12"
            return httpx.Response(429, headers={"Retry-After": wait})
        return ok(awb="a", opted_out=True)
    c = factory(handler)
    assert c.resolve("op", "a", "opt-out", {}) == "confirmed"
    assert calls[1][0] - calls[0][0] >= 12
    assert calls[1][1:] == calls[0][1:]


def test_read_retry(factory):
    times = []
    def handler(req):
        times.append(c.clock())
        if len(times) == 1:
            return httpx.Response(500)
        if len(times) == 2:
            raise httpx.ReadTimeout("private")
        return ok(data=[], next_page=None)
    c = factory(handler)
    c.page()
    assert times[1] - times[0] >= .5
    assert times[2] - times[1] >= 1


def test_timeout_bounded_and_safe(factory, caplog):
    calls = []
    def handler(req):
        calls.append(1)
        raise httpx.ConnectTimeout("private-test 9999999999 Sample Street")
    with pytest.raises(TmsError) as err:
        factory(handler).page()
    assert len(calls) == 4
    for private in ("private-test", "9999999999", "Sample Street"):
        assert private not in str(err.value) + caplog.text


BOOK = {"date": "2026-12-26", "slot": "morning", "note": "confirmed"}


@pytest.mark.parametrize("failure", ["timeout", "500", "crash"])
def test_lost_booking(factory, failure):
    posts = []
    def handler(req):
        if req.method == "POST":
            posts.append(req.headers["idempotency-key"])
            with c.store.transaction() as db:
                assert db.execute("SELECT idem FROM operations").fetchone()[0] == posts[0]
            if failure == "500":
                return httpx.Response(500)
            if failure == "crash":
                raise SystemExit
            raise httpx.ReadTimeout("lost")
        return ok(awb="a", status="REATTEMPT_SCHEDULED", next_attempt=BOOK,
                  timeline=[{"event": "REATTEMPT_SCHEDULED", "at": "now"}])
    c = factory(handler)
    if failure == "crash":
        with pytest.raises(SystemExit):
            c.resolve("op", "a", "reattempt", BOOK)
    else:
        assert c.resolve("op", "a", "reattempt", BOOK) == "confirmed"
    c = factory(handler)
    c.recover()
    for op in ("op", "duplicate"):
        assert c.resolve(op, "a", "reattempt", BOOK) == "confirmed"
    assert len(posts) == 1
    assert c.store.timeline(c.tenant, "a")[-1]["event"] == "reattempt.confirmed"


def test_uncertain_no_replay(factory):
    posts = []
    def handler(req):
        if req.method == "POST":
            posts.append(req)
            return httpx.Response(500)
        return ok(awb="a", status="NDR", timeline=[])
    for _ in range(2):
        assert factory(handler).resolve("op", "a", "reattempt", BOOK) == "unknown"
    assert len(posts) == 1


@pytest.mark.parametrize("pin", ["12345", "000000", "123456"])
def test_bad_pin(factory, pin):
    calls = []
    def handler(req):
        calls.append(req.method)
        return ok(pincode=pin, valid=True, serviceable=False)
    with pytest.raises(Rejected):
        factory(handler).resolve("op", "a", "address",
                                 dict(line1="1 test", landmark="Park", city="City", pincode=pin))
    assert calls == (["GET"] if pin == "123456" else [])


@pytest.mark.parametrize("day", ["2026-12-27", "2026-12-29", "2026-12-24", "bad"])
def test_invalid_dates(factory, day):
    with pytest.raises(Rejected):
        factory(lambda req: pytest.fail()).resolve("op", "a", "reattempt", dict(BOOK, date=day))


@pytest.mark.parametrize("kind,body,result", [
    ("payment-mode", {"mode": "prepaid"}, {"payment_mode": "PREPAID_PENDING"}),
    ("rto", {"reason": "confirmed"}, {"status": "RTO_CONFIRMED"}),
    ("address", dict(line1="2 test", landmark="Park", city="City", pincode="123456"), {}),
])
def test_write_shapes(factory, kind, body, result):
    def handler(req):
        if req.method == "GET":
            assert req.url.path == "/v1/pincodes/123456"
            return ok(pincode="123456", valid=True, serviceable=True)
        assert req.url.path == "/v1/shipments/a/" + kind
        assert json.loads(req.content) == body
        return ok(awb="a", address=body, **result)
    assert factory(handler).resolve("op", "a", kind, body) == "confirmed"


def test_health(tmp_path, monkeypatch):
    from cryptography.fernet import Fernet
    monkeypatch.setenv("SESSION_KEY", Fernet.generate_key().decode())
    from fastapi.testclient import TestClient
    from backend.main import app
    monkeypatch.setenv("TMS_API_KEY", "")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "health.db"))
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok", "poller": False}


def test_repeated_cursor_rejected(factory):
    c = factory(lambda req: ok(data=[], next_page=1))
    with pytest.raises(TmsError):
        c.poll()


def test_429_cooldown_survives_restart(factory):
    def handler(req):
        return httpx.Response(429, headers={"Retry-After": "120"})
    with pytest.raises(TmsError):
        factory(handler).page()
    with pytest.raises(TmsError):
        factory(lambda req: pytest.fail("cooldown bypassed")).page()


def test_duplicate_timeline_and_source_time(factory):
    c = factory(lambda req: ok(awb="a", timeline=[
        {"at": "2026-12-26T12:30:00Z", "event": "DELIVERY_FAILED", "detail": "private"}]))
    c.shipment("a")
    c.shipment("a")
    rows = c.store.timeline(c.tenant, "a")
    assert len(rows) == 1 and rows[0]["source_at"] == "2026-12-26T12:30:00Z"
    assert "private" not in str(rows)


def test_conflicting_booking(factory):
    c = factory(lambda req: ok(awb="a", status="REATTEMPT_SCHEDULED", next_attempt=BOOK))
    assert c.resolve("one", "a", "reattempt", BOOK) == "confirmed"
    for op in ("one", "two"):
        with pytest.raises(Rejected):
            c.resolve(op, "a", "reattempt", dict(BOOK, slot="evening"))

