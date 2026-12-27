import hashlib
import json
import logging
import random
import re
import sqlite3
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import httpx

BASE = "https://d2fx6o52qv8n2b.cloudfront.net/v1/"
IST = timezone(timedelta(hours=5, minutes=30))
for name in ("httpx", "httpcore"):
    logging.getLogger(name).setLevel(logging.WARNING)


class TmsError(Exception):
    """Only fixed safe descriptions cross the client boundary."""


class Rejected(TmsError):
    pass


def retry_delay(raw, now):
    try:
        if raw.isdigit():
            return float(int(raw))
        return max(0, parsedate_to_datetime(raw).timestamp() - now)
    except (ValueError, TypeError, OverflowError):
        return 60


def validate_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise Rejected("invalid identifier")


class TMS:
    def __init__(self, store, key, transport=None, clock=time.time, sleep=time.sleep):
        if not key or not key.isascii() or not key.isprintable() or " " in key:
            raise TmsError("invalid configuration")
        self.store = store
        self.tenant = hashlib.sha256(key.encode()).hexdigest()
        self.clock, self.sleep = clock, sleep
        self.http = httpx.Client(base_url=BASE, headers={"Authorization": "Bearer " + key},
                                 timeout=8, transport=transport, trust_env=False,
                                 follow_redirects=False)

    def close(self):
        self.http.close()

    def _request(self, path, params=None, payload=None, idem=None, guard=None):
        for attempt in range(4):
            while delay := self.store.reserve(self.tenant, self.clock):
                if delay > 65:
                    raise TmsError("rate limit cooldown")
                self.sleep(delay)
            if guard:
                guard()
            try:
                if idem:
                    response = self.http.post(path, json=payload, headers={"Idempotency-Key": idem})
                else:
                    response = self.http.get(path, params=params)
            except httpx.TransportError:
                response = None
            if response is not None:
                code = response.status_code
                if code == 429:
                    delay = retry_delay(response.headers.get("Retry-After", ""), self.clock())
                    self.store.defer(self.tenant, self.clock() + delay)
                elif 200 <= code < 300:
                    try:
                        result = response.json()
                    except ValueError:
                        result = None
                    if isinstance(result, dict):
                        return result
                    raise TmsError("invalid TMS response")
                elif code in (400, 401, 403, 404, 422):
                    raise Rejected(f"TMS rejected request ({code})")
                elif code < 500 and code != 408:
                    raise TmsError("unexpected TMS status")
            # A throttle explicitly declined the request. Other write failures
            # may have committed, so leave this loop for read-only reconciliation.
            if idem and (response is None or response.status_code != 429):
                raise TmsError("uncertain write")
            if attempt < 3:
                self.sleep(.5 * 2**attempt + random.uniform(0, .25))
        raise TmsError("TMS retry budget exhausted")

    def page(self, number=1, status="open", awb=None):
        if status not in ("open", "closed") or type(number) is not int or number < 1:
            raise Rejected("invalid feed query")
        params = {"page": number, "per_page": 50, "status": status}
        if awb:
            validate_id(awb)
            params["awb"] = awb
        data = self._request("ndr", params=params)
        rows = data.get("data")
        nxt = data.get("next_page")
        if not isinstance(rows, list) or "next_page" not in data or (
                nxt is not None and (type(nxt) is not int or nxt <= number)):
            raise TmsError("invalid feed")
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("ndr_id"), str) or not row["ndr_id"]:
                raise TmsError("invalid event")
            validate_id(row.get("awb"))
        return rows, nxt

    def poll(self, stopped=lambda: False, on_event=None):
        with self.store.transaction() as db:
            cursor = db.execute("SELECT page FROM sync WHERE tenant=?", (self.tenant,)).fetchone()
        number = cursor[0] if cursor else 1
        while number and not stopped():
            rows, number = self.page(number)
            if on_event:
                for row in rows:
                    on_event(row)
            self.store.ingest(self.tenant, rows, number)

    def shipment(self, awb):
        validate_id(awb)
        data = self._request("shipments/" + awb)
        if data.get("awb") != awb or not isinstance(data.get("timeline"), list):
            raise TmsError("invalid shipment")
        with self.store.transaction() as db:
            for item in data["timeline"]:
                if not isinstance(item, dict):
                    raise TmsError("invalid timeline")
                ref = hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()
                event = item.get("event")
                if not isinstance(event, str) or not re.fullmatch("[A-Z_]{2,50}", event):
                    event = "OTHER"
                self.store.record(db, self.tenant, awb, "tms." + event, ref, item.get("at"))
        return data

    def serviceable(self, pin):
        if not isinstance(pin, str) or not re.fullmatch("[1-9][0-9]{5}", pin):
            return False
        result = self._request("pincodes/" + pin)
        return (str(result.get("pincode")) == pin and result.get("valid") is True
                and result.get("serviceable") is True)

    def _check_date(self, body):
        today = datetime.fromtimestamp(self.clock(), IST).date()
        try:
            day = date.fromisoformat(body["date"])
        except (TypeError, ValueError):
            day = None
        if (not day or day.isoformat() != body["date"] or day.weekday() == 6
                or not today <= day <= today + timedelta(days=3)
                or body["slot"] not in ("morning", "afternoon", "evening")):
            raise Rejected("invalid delivery window")

    @staticmethod
    def _matches(awb, kind, body, result):
        if result.get("awb") != awb:
            return False
        if kind == "reattempt":
            target = result.get("next_attempt")
            return (result.get("status") == "REATTEMPT_SCHEDULED" and isinstance(target, dict)
                    and all(target.get(k) == body[k] for k in ("date", "slot")))
        if kind == "address":
            address = result.get("address")
            return isinstance(address, dict) and all(address.get(k) == v for k, v in body.items())
        if kind == "payment-mode":
            return result.get("payment_mode") in ("PREPAID_PENDING", "PREPAID")
        if kind == "rto":
            return result.get("status") == "RTO_CONFIRMED"
        return kind == "opt-out" and result.get("opted_out") is True

    def _finish(self, op, state):
        with self.store.transaction() as db:
            changed = db.execute("""UPDATE operations SET state=? WHERE tenant=? AND id=?
                                    AND state IN ('sending','unknown') AND state!=?""",
                                 (state, self.tenant, op["id"], state)).rowcount
            if changed:
                self.store.record(db, self.tenant, op["awb"], op["kind"] + "." + state, op["idem"] + state)
            return db.execute("SELECT state FROM operations WHERE tenant=? AND id=?",
                              (self.tenant, op["id"])).fetchone()[0]

    def reconcile(self, op):
        try:
            result = self.shipment(op["awb"])
            if self._matches(op["awb"], op["kind"], json.loads(op["payload"]), result):
                return self._finish(op, "confirmed")
        except TmsError:
            pass
        return self._finish(op, "unknown")

    def recover(self, stopped=lambda: False):
        with self.store.transaction() as db:
            ops = db.execute("""SELECT * FROM operations WHERE tenant=?
                                AND state IN ('sending','unknown')""", (self.tenant,)).fetchall()
        for op in ops:
            if stopped():
                break
            self.reconcile(op)

    def resolve(self, operation_id, awb, kind, body, allowed=lambda: True):
        """Internal API. Caller supplies a stable intent ID and confirmed fields."""
        validate_id(awb)
        validate_id(operation_id)
        fields = {"reattempt": {"date", "slot", "note"},
                  "address": {"line1", "landmark", "city", "pincode"},
                  "payment-mode": {"mode"}, "opt-out": set(), "rto": {"reason"}}
        if (kind not in fields or not isinstance(body, dict) or set(body) != fields[kind]
                or any(not isinstance(v, str) or not v.strip() for v in body.values())):
            raise Rejected("invalid resolution fields")
        payload = json.dumps(body, sort_keys=True)
        body = json.loads(payload)
        with self.store.transaction() as db:
            existing = db.execute("SELECT * FROM operations WHERE tenant=? AND id=?",
                                  (self.tenant, operation_id)).fetchone()
            duplicate = db.execute("""SELECT * FROM operations WHERE tenant=? AND awb=? AND kind=?
                                    AND (payload=? OR (kind='reattempt' AND state!='rejected'))""",
                                   (self.tenant, awb, kind, payload)).fetchone()
        if existing and (existing["awb"], existing["kind"], existing["payload"]) != (awb, kind, payload):
            raise Rejected("operation ID conflict")
        op = existing or duplicate
        if op:
            if op["payload"] != payload:
                raise Rejected("booking already exists")
            return self.reconcile(op) if op["state"] in ("sending", "unknown") else op["state"]

        def guard():
            if not allowed():
                raise Rejected("policy changed")
            if kind == "reattempt":
                self._check_date(body)

        guard()
        if kind == "address" and not self.serviceable(body["pincode"]):
            raise Rejected("invalid or unserved pincode")
        if kind == "payment-mode" and body["mode"] != "prepaid":
            raise Rejected("invalid payment mode")

        idem = str(uuid.uuid4())
        try:
            with self.store.transaction() as db:
                db.execute("INSERT INTO operations VALUES(?,?,?,?,?,?,'sending')",
                           (self.tenant, operation_id, awb, kind, payload, idem))
                self.store.record(db, self.tenant, awb, kind + ".sending", idem)
                op = db.execute("SELECT * FROM operations WHERE idem=?", (idem,)).fetchone()
        except sqlite3.IntegrityError:
            raise Rejected("conflicting shipment operation") from None
        try:
            result = self._request(f"shipments/{awb}/{kind}", payload=body, idem=idem, guard=guard)
            if self._matches(awb, kind, body, result):
                return self._finish(op, "confirmed")
        except Rejected:
            return self._finish(op, "rejected")
        except TmsError:
            pass
        self._finish(op, "unknown")
        return self.reconcile(op)

