import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from contextlib import contextmanager
from datetime import datetime

from cryptography.fernet import Fernet

from . import brands, policy
from .tms import IST, TMS, TmsError, Rejected


class Engine:
    def __init__(self, store, secret, provider=None, factory=TMS, clock=time.time,
                 reminder=1800, escalation=1800):
        self.store, self.provider, self.factory = store, provider, factory
        self.cipher = Fernet(secret)
        self.clock, self.reminder, self.escalation = clock, reminder, escalation
        self.locks = [threading.Lock() for _ in range(128)]
        self.salt = secret.encode() if isinstance(secret, str) else secret
        with store.transaction() as db:
            for row in db.execute("SELECT * FROM chats WHERE phase='processing'").fetchall():
                self.transition(db, row, "ops", "interrupted")

    @contextmanager
    def client(self, key):
        client = self.factory(self.store, key)
        try:
            yield client
        finally:
            client.close()

    def start(self, key, awb, scope="desk"):
        with self.client(key) as client:
            rows, _ = client.page(awb=awb)
            event = next((r for r in rows if r["awb"] == awb), None)
            if not event:
                raise LookupError
            return self.open(key, client.tenant, event, scope)

    def open(self, key, tenant, event, scope="desk"):
        customer = event["customer"]
        awb = event["awb"]
        phone = re.sub(r"\D", "", str(customer.get("phone") or ""))[-10:] or awb
        contact = hmac.digest(self.salt, phone.encode(), "sha256").hex()
        code = policy.REASONS[event["reason_code"]]
        lang = customer.get("preferred_language")
        brand = brands.profile(event.get("brand"))
        state = dict(lang=lang if lang in brand.languages else brand.languages[0], wait=code,
                     brand=event.get("brand"),
                     city=event["address"]["city"], fields={})
        with self.store.transaction() as db:
            existing = db.execute("SELECT * FROM chats WHERE tenant=? AND awb=? AND scope=?",
                                  (tenant, awb, scope)).fetchone()
            if existing:
                return existing["id"], []
            cid = secrets.token_urlsafe(32)
            blocked = db.execute("SELECT 1 FROM suppression WHERE tenant=? AND contact=?",
                                 (tenant, contact)).fetchone()
            db.execute("""INSERT INTO chats(id,tenant,awb,contact,scope,secret,state,phase,due)
                          VALUES(?,?,?,?,?,?,?,?,?)""", (cid, tenant, awb, contact, scope,
                       self.cipher.encrypt(key.encode()), json.dumps(state),
                       "blocked" if blocked else "waiting", None if blocked else self.clock()+self.reminder))
            if blocked:
                return cid, []
            text = brands.opener(brand, state["lang"], policy.say(code, state["lang"]))
            if not lang:
                names = dict(en="English", hi="हिंदी", hinglish="Hinglish", ta="தமிழ்")
                text += " " + " / ".join(names[k] for k in brand.languages) + "?"
            self.save(db, cid, "bot", text)
            self.store.record(db, tenant, awb, "chat.opened." + code)
            return cid, [text]

    def save(self, db, cid, role, text, external=None):
        db.execute("INSERT INTO messages(chat,at,role,text,external_id) VALUES(?,?,?,?,?)",
                   (cid, self.clock(), role, text, external))

    def row(self, db, cid, scope):
        row = db.execute("SELECT * FROM chats WHERE id=? AND scope=?", (cid, scope)).fetchone()
        if not row:
            raise LookupError
        return row

    def transition(self, db, row, phase, outcome=None):
        db.execute("UPDATE chats SET phase=?,outcome=?,due=NULL WHERE id=?", (phase, outcome, row["id"]))
        self.store.record(db, row["tenant"], row["awb"], "chat." + phase + "." + (outcome or "turn"))

    def takeover(self, cid, scope="desk"):
        with self.store.transaction() as db:
            row = self.row(db, cid, scope)
            if row["phase"] not in ("blocked", "closed"):
                self.transition(db, row, "ops", "takeover")

    def sync_stop(self, row):
        try:
            with self.client(self.cipher.decrypt(row["secret"]).decode()) as c:
                status = c.resolve(row["id"] + "_stop", row["awb"], "opt-out", {})
            if status == "confirmed":
                with self.store.transaction() as db:
                    db.execute("UPDATE suppression SET synced=1 WHERE chat=?", (row["id"],))
        except TmsError:
            pass

    def opt_out(self, cid, scope, text):
        with self.store.transaction() as db:
            row = self.row(db, cid, scope)
            if not db.execute("INSERT OR IGNORE INTO suppression(tenant,contact,chat) VALUES(?,?,?)",
                              (row["tenant"], row["contact"], cid)).rowcount:
                return []
            self.save(db, cid, "customer", text)
            db.execute("""UPDATE chats SET phase='blocked',
                          outcome=CASE WHEN outcome IN ('reattempt','prepaid','address_update','rto')
                              THEN outcome ELSE 'opt_out' END,due=NULL
                          WHERE tenant=? AND contact=?""", (row["tenant"], row["contact"]))
            self.store.record(db, row["tenant"], row["awb"], "chat.opt_out")
            replies = []
            if row["phase"] != "ops":
                ack = policy.say("opt_out", json.loads(row["state"])["lang"])
                self.save(db, cid, "bot", ack)
                replies.append(ack)
        self.sync_stop(row)
        return replies

    def message(self, cid, text, scope="desk", external=None):
        t = policy.normalize(text)
        if policy.stop(t):
            return self.opt_out(cid, scope, text)
        with self.locks[hash(cid) % len(self.locks)]:
            with self.store.transaction() as db:
                row = self.row(db, cid, scope)
                if row["phase"] == "blocked":
                    return []
                if external and db.execute("SELECT 1 FROM messages WHERE chat=? AND external_id=?",
                                           (cid, external)).fetchone():
                    return []
                self.save(db, cid, "customer", text, external)
                if row["phase"] in ("ops", "closed"):
                    self.store.record(db, row["tenant"], row["awb"], "chat.customer.received")
                    return []
                self.transition(db, row, "processing")
            state = json.loads(row["state"])
            brand = brands.profile(state.get("brand"))
            desired = policy.language(t, state["lang"])
            lang = state["lang"] = desired if desired in brand.languages else brand.languages[0]
            flags = policy.cues(t)
            hint = None
            model_cues = {"availability", "location", "cash_issue", "retry", "other"}
            local_only = {"attack", "human", "offer", "abuse", "address", "negated"}
            if self.provider and set(flags) & model_cues and not set(flags) & local_only:
                result, usage = self.provider.classify(lang, flags)
                with self.store.transaction() as db:
                    db.execute("""INSERT INTO usage VALUES(:chat,:at,:model,:tokens_in,:tokens_out,:ms,:usd,:valid)""",
                               {**usage, "chat":cid, "at":self.clock()})
                if result and result.confidence == "high":
                    hint = result.prompt

            def allowed():
                with self.store.transaction() as db:
                    return self.row(db, cid, scope)["phase"] == "processing"

            if not allowed():
                return []
            code, kind, body = policy.decide(state, text, datetime.fromtimestamp(self.clock(), IST).date(), hint)
            if desired not in brand.languages or (kind and kind not in brand.actions):
                code, kind = "ops", None
            if code == "redirect":
                state["redirects"] = state.get("redirects", 0) + 1
                if brand.escalate_after and state["redirects"] >= brand.escalate_after:
                    code = "ops"
            phase = "waiting"
            outcome = code if code in ("redirect", "no_promise", "close_politely") else None
            if code == "close_politely":
                phase = "closed"
            if code == "ops":
                phase, outcome = "ops", "review_requested"
            if kind or code == "confirm":
                try:
                    with self.client(self.cipher.decrypt(row["secret"]).decode()) as client:
                        if code == "confirm":
                            if not client.serviceable(state["fields"]["pincode"]):
                                code = "pin"
                                state["fields"].pop("pincode")
                        else:
                            status = client.resolve(secrets.token_hex(16), row["awb"], kind, body, allowed)
                            if status == "confirmed":
                                phase, outcome = "closed", code
                            else:
                                phase, outcome, code = "ops", status, "ops"
                except Rejected:
                    phase, outcome, code = "ops", "rejected", "ops"
                except TmsError:
                    phase, outcome, code = "ops", "unknown", "ops"
            reply = policy.say(code, lang)
            if code == "reattempt":
                slots = {"morning": ("morning", "subah", "सुबह", "காலை"),
                         "afternoon": ("afternoon", "dopahar", "दोपहर", "மதியம்"),
                         "evening": ("evening", "shaam", "शाम", "மாலை")}
                reply += " " + body["date"] + " " + slots[body["slot"]][policy.LANGS.index(lang)]
            if code == "confirm":
                reply += " " + ", ".join(state["fields"][k] for k in ("line1", "landmark", "city", "pincode"))
            state["wait"] = "retry" if code == "invalid" else code
            with self.store.transaction() as db:
                if self.row(db, cid, scope)["phase"] != "processing":
                    return []
                self.transition(db, row, phase, outcome)
                db.execute("UPDATE chats SET state=? WHERE id=?", (json.dumps(state), cid))
                self.save(db, cid, "bot", reply)
            return [reply]

    def tick(self):
        now = self.clock()
        with self.store.transaction() as db:
            for row in db.execute("SELECT * FROM chats WHERE phase='waiting' AND due<=?", (now,)).fetchall():
                if row["reminded"]:
                    self.transition(db, row, "ops", "no_reply")
                else:
                    self.save(db, row["id"], "bot", policy.say("remind", json.loads(row["state"])["lang"]))
                    db.execute("UPDATE chats SET reminded=1,due=? WHERE id=?", (now+self.escalation, row["id"]))
                    self.store.record(db, row["tenant"], row["awb"], "chat.reminder")
            pending = db.execute("SELECT * FROM chats WHERE id IN (SELECT chat FROM suppression WHERE synced=0)").fetchall()
        for row in pending:
            self.sync_stop(row)
