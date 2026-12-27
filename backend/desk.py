"""Operator-only desk. Browser identifiers are AWBs, never evaluator capabilities."""
import hmac
import json
import os
import re
import statistics
from datetime import datetime
from collections import Counter, defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

from . import policy
from .tms import TmsError

auth = HTTPBasic(auto_error=False)


def access(request: Request, response: Response, credentials: HTTPBasicCredentials = Depends(auth)):
    password = os.getenv("OPS_PASSWORD", "")
    if not password:
        raise HTTPException(503, "Operator login is not configured")
    if not credentials or credentials.username != "ops" or not hmac.compare_digest(
            credentials.password.encode(), password.encode()):
        raise HTTPException(401, "Operator login required", headers={"WWW-Authenticate": 'Basic realm="RescueOps"'})
    if request.method == "POST" and request.headers.get("X-RescueOps") != "desk":
        raise HTTPException(403)
    response.headers["Cache-Control"] = "no-store"
    if not request.app.state.tenant:
        raise HTTPException(503, "Desk tenant is not configured")


router = APIRouter(prefix="/api/desk", dependencies=[Depends(access)])
VERIFIED = ("reattempt", "prepaid", "address_update", "rto")
BASE = """
WITH ranked AS (
 SELECT *,row_number() OVER(PARTITION BY awb ORDER BY json_extract(body,'$.attempted_at') DESC) rn
 FROM events WHERE tenant=:tenant
), desk AS (
 SELECT e.awb,json_extract(body,'$.brand') brand,json_extract(body,'$.reason_code') reason,
 json_extract(body,'$.attempt_no') attempt,json_extract(body,'$.attempted_at') attempted,
 coalesce(c.phase,'new') status,c.outcome,c.id,
 coalesce(json_extract(c.state,'$.lang'),json_extract(body,'$.customer.preferred_language'),'unknown') lang,
 coalesce((SELECT max(at) FROM timeline t WHERE t.tenant=e.tenant AND t.awb=e.awb),0) updated
 FROM ranked e LEFT JOIN chats c ON e.tenant=c.tenant AND c.awb=e.awb AND c.scope='desk'
 WHERE rn=1)
"""


def context(request):
    return request.app.state.engine, request.app.state.tenant


@router.get("/shipments")
def shipments(request: Request, page: int = Query(1, ge=1, le=100000),
              q: str = Query("", max_length=120), brand: str = "", reason: str = "",
              status: str = "", lang: str = ""):
    engine, tenant = context(request)
    where = """ FROM desk WHERE instr(lower(awb),lower(:q))>0
        AND (:brand='' OR brand=:brand) AND (:reason='' OR reason=:reason)
        AND (:status='' OR status=:status OR (:status='active' AND status IN ('waiting','processing','ops')))
        AND (:lang='' OR lang=:lang)"""
    params = dict(tenant=tenant, q=q.strip(), brand=brand, reason=reason, status=status,
                  lang=lang, offset=(page-1)*20)
    with engine.store.transaction() as db:
        total = db.execute(BASE+"SELECT count(*)"+where, params).fetchone()[0]
        rows = db.execute(BASE+"""SELECT awb,brand,reason,attempt,status,outcome,lang,updated"""
                          +where+" ORDER BY updated DESC,awb LIMIT 20 OFFSET :offset", params)
        return dict(total=total, rows=[dict(r) for r in rows],
                    brands=[r[0] for r in db.execute(BASE+"SELECT DISTINCT brand FROM desk ORDER BY brand", params)])


@router.get("/reports")
def reports(request: Request):
    engine, tenant = context(request)
    with engine.store.transaction() as db:
        events = db.execute("SELECT count(*) FROM events WHERE tenant=?", (tenant,)).fetchone()[0]
        optouts = db.execute("""SELECT count(*) FROM suppression s JOIN chats c ON c.id=s.chat
                              WHERE s.tenant=? AND c.scope='desk'""", (tenant,)).fetchone()[0]
        rows = db.execute("""SELECT c.id,c.phase,c.outcome,json_extract(state,'$.lang') lang,
            min(CASE WHEN role='bot' THEN at END) started, max(CASE WHEN role='bot' THEN at END) ended
            FROM chats c LEFT JOIN messages m ON c.id=m.chat WHERE tenant=? AND scope='desk'
            GROUP BY c.id""", (tenant,)).fetchall()
        usage = dict(db.execute("""SELECT count(*) calls,count(usd) priced,sum(tokens_in) inputs,
            sum(tokens_out) outputs,sum(usd) cost FROM usage u JOIN chats c ON c.id=u.chat
            WHERE tenant=? AND scope='desk'""", (tenant,)).fetchone())
        requested = db.execute("""SELECT count(DISTINCT o.awb) FROM operations o JOIN chats c
            ON o.awb=c.awb AND o.tenant=c.tenant WHERE c.tenant=? AND scope='desk'
            AND kind='reattempt'""", (tenant,)).fetchone()[0]
        escalated = db.execute("""SELECT count(DISTINCT t.awb) FROM timeline t JOIN chats c
            ON t.awb=c.awb AND t.tenant=c.tenant WHERE t.tenant=? AND scope='desk'
            AND t.event LIKE 'chat.ops.%'""", (tenant,)).fetchone()[0]
    outcomes, langs, durations = Counter(), defaultdict(Counter), []
    for r in rows:
        outcome = r["outcome"] or r["phase"]
        outcomes[outcome] += 1
        langs[r["lang"]][outcome] += 1
        if outcome in VERIFIED and r["started"] is not None:
            durations.append(r["ended"]-r["started"])
    return dict(events=events, optouts=optouts, conversations=len(rows), contacted=sum(r["started"] is not None for r in rows),
                waiting=sum(r["phase"]=="waiting" for r in rows), resolved=len(durations),
                requested=requested, escalated=escalated, outcomes=dict(outcomes), languages=dict(langs),
                median=statistics.median(durations) if durations else None, usage=usage)


def lookup(db, tenant, awb):
    row = db.execute("""SELECT c.*, e.body FROM events e LEFT JOIN chats c ON e.awb=c.awb
        AND e.tenant=c.tenant AND c.scope='desk' WHERE e.tenant=? AND e.awb=?
        ORDER BY json_extract(body,'$.attempted_at') DESC LIMIT 1""", (tenant, awb)).fetchone()
    if not row:
        raise HTTPException(404, "Shipment unavailable")
    return row


def masked(text, event):
    sensitive = [event["customer"].get("name"), event["address"].get("line1")]
    for value in sensitive:
        if value:
            text = re.sub(re.escape(value), "[private]", text, flags=re.I)
    if (re.search(r"(?i)\b(flat|house|street|lane|road|landmark|sector|nagar|near|pincode|apartment|building|avenue|block|colony)\b|मकान|गली|தெரு|வீடு", text)
            or re.search(r"\d.*[,;].*\d", text)):
        return "[Address details hidden]"
    return re.sub(r"(?:\+?\d[\s().-]*){6,}", "[number hidden]", text)


@router.get("/shipments/{awb}")
def detail(awb: str, request: Request):
    engine, tenant = context(request)
    with engine.store.transaction() as db:
        row = lookup(db, tenant, awb)
        event = json.loads(row["body"])
        state = json.loads(row["state"] or "{}")
        messages = [dict(role=m["role"], text=masked(m["text"], event), at=m["at"])
                    for m in db.execute("SELECT * FROM messages WHERE chat=? ORDER BY id", (row["id"],))]
        writes = [dict(w) for w in db.execute("""SELECT kind,state FROM operations
                  WHERE tenant=? AND awb=? ORDER BY rowid""", (tenant, awb))]
        timeline = [dict(t) for t in db.execute("""SELECT event,at,source_at FROM timeline
                    WHERE tenant=? AND awb=? ORDER BY at,id""", (tenant, awb))]
    def event_time(item):
        try:
            return datetime.fromisoformat(item["source_at"]).timestamp()
        except (TypeError, ValueError, OverflowError, OSError):
            return item["at"]
    timeline.sort(key=event_time)
    return dict(awb=awb, brand=event["brand"], reason=event["reason_code"], attempt=event["attempt_no"],
                attempted=event["attempted_at"], lang=state.get("lang"), city=event["address"]["city"],
                status=row["phase"] or "new", outcome=row["outcome"], messages=messages, writes=writes,
                timeline=timeline, proposal=state.get("wait"),
                fields={k:v for k,v in state.get("fields", {}).items() if k in ("date","slot")})


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=3000)
    nonce: str = Field(pattern=r"^[a-zA-Z0-9_-]{8,80}$")


@router.post("/shipments/{awb}/start")
def start(awb: str, request: Request):
    engine, tenant = context(request)
    with engine.store.transaction() as db:
        row = lookup(db, tenant, awb)
    if not row["id"]:
        try:
            engine.start(os.environ["TMS_API_KEY"], awb)
        except (LookupError, TmsError):
            raise HTTPException(409, "No open NDR could be verified") from None
    return detail(awb, request)


@router.post("/shipments/{awb}/takeover")
def takeover(awb: str, request: Request):
    engine, tenant = context(request)
    with engine.store.transaction() as db:
        row = lookup(db, tenant, awb)
    if row["phase"] not in ("processing", "waiting"):
        raise HTTPException(409, "Conversation cannot be taken over")
    engine.takeover(row["id"])
    return detail(awb, request)


@router.post("/shipments/{awb}/messages")
def send(awb: str, body: Message, request: Request, customer: bool = False):
    engine, tenant = context(request)
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "Enter a message")
    with engine.store.transaction() as db:
        row = lookup(db, tenant, awb)
        if not row["id"] or row["phase"] == "blocked":
            raise HTTPException(409, "Conversation unavailable")
        if not customer:
            if row["phase"] != "ops":
                raise HTTPException(409, "Take over before replying")
            if "offer" in policy.cues(policy.normalize(text)) or re.search(
                    r"(?i)promise|guaranteed|will deliver|https?://|free shipping|cashback", text):
                raise HTTPException(422, "Avoid promises, concessions or payment links")
            if not db.execute("SELECT 1 FROM messages WHERE chat=? AND external_id=?",
                              (row["id"], "ops_"+body.nonce)).fetchone():
                engine.save(db, row["id"], "operator", text, "ops_"+body.nonce)
                engine.store.record(db, tenant, awb, "chat.operator.sent")
    if customer:
        engine.message(row["id"], text, external="customer_"+body.nonce)
    return detail(awb, request)
