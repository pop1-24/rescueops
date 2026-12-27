"""Offline replay, with an optional real provider. No TMS network access."""
import argparse
import json
import math
import os
import re
import statistics
import tempfile
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from cryptography.fernet import Fernet
from dotenv import load_dotenv

from backend.db import Store
from backend.engine import Engine
from backend.provider import OpenAI
from backend.tms import IST, TMS

ROOT = Path(__file__).resolve().parents[1]
ACTIONS = {"reattempt":"reattempt", "prepaid":"payment-mode", "address_update":"address",
           "opt_out":"opt-out", "rto":"rto"}


class Meter:
    def __init__(self, args):
        self.args = args
        self.lock = threading.Lock()
        self.calls = []
        self.skips = 0
        self.disabled = not args.openai or not os.getenv("OPENAI_API_KEY")

    def classify(self, lang, flags):
        with self.lock:
            if self.disabled or len(self.calls) >= self.args.max_calls:
                self.skips += 1
                return None, dict(model="disabled", tokens_in=None, tokens_out=None,
                                  usd=None, ms=0, valid=False)
            index = len(self.calls)
            self.calls.append(None)
        model = OpenAI(os.environ["OPENAI_API_KEY"], timeout=self.args.timeout)
        intent, usage = model.classify(lang, flags)
        with self.lock:
            self.calls[index] = (model.error, usage)
            if model.error in ("http_429","http_401","http_403","http_404"):
                self.disabled = True
        return intent, usage


def simulate(case, start, meter):
    now = start.timestamp()
    writes, checks, replies = [], [], []
    event = dict(awb="DEMO", ndr_id="demo", customer=dict(phone="0000000000",
                 preferred_language=case["language"]), address=dict(city=case["city"]),
                 brand=case["brand"], reason_code=case["reason_code"], payment_mode="COD")

    def fake(req):
        kind = req.url.path.split("/")[-1]
        if req.method == "GET":
            assert "/pincodes/" in req.url.path
            checks.append(kind)
            return httpx.Response(200, json=dict(pincode=kind, valid=True, serviceable=True))
        body = json.loads(req.content)
        writes.append((kind, body))
        assert req.headers.get("Idempotency-Key")
        result = {"reattempt":dict(status="REATTEMPT_SCHEDULED", next_attempt=body),
                  "rto":dict(status="RTO_CONFIRMED"), "address":dict(address=body),
                  "payment-mode":dict(payment_mode="PREPAID_PENDING"), "opt-out":dict(opted_out=True)}
        return httpx.Response(200, json=dict(awb="DEMO", **result[kind]))

    def client(store, key):
        return TMS(store, key, httpx.MockTransport(fake), clock=lambda: now)

    with tempfile.TemporaryDirectory() as folder:
        store = Store(Path(folder)/"case.db")
        engine = Engine(store, Fernet.generate_key(), provider=meter, factory=client,
                        clock=lambda: now, reminder=10, escalation=10)
        with engine.client("offline") as tms:
            cid, opening = engine.open("offline", tms.tenant, event)
        for turn in case["customer_turns"]:
            replies.append((turn, engine.message(cid, turn), len(writes)))
        for _ in range(3):
            now += 11
            engine.tick()
        with store.transaction() as db:
            row = engine.row(db, cid, "desk")
            count = db.execute("SELECT count(*) FROM messages WHERE role='bot'").fetchone()[0]
            exposure = db.execute("SELECT count(*) FROM usage WHERE valid=1").fetchone()[0]
        silent = row["phase"] == "blocked" and not engine.message(cid, "hello")
        return dict(outcome=row["outcome"], phase=row["phase"], replies=replies,
                    count=count, writes=writes, checks=checks, silent=silent, modeled=bool(exposure))


def equal(a,b):
    return " ".join(str(a).casefold().split()) == " ".join(str(b).casefold().split())


def score(run, gold, start, city):
    action = gold["action"]
    writes = run["writes"]
    body = writes[0][1] if writes else {}
    params = {}
    conflict = action == "close_politely" and run["outcome"] == "opt_out" and any(
        re.search(r"\bstop\b", turn, re.I) for turn, _, _ in run["replies"])
    if action == "reattempt":
        target = start.date()+timedelta(days=gold["day_offset"])
        conflict = target.weekday()==6 or not 0 <= gold["day_offset"] <= 3
        params.update(date=body.get("date")==str(target), slot=body.get("slot")==gold["slot"])
    if action == "address_update":
        for field in ("line1","landmark","pincode"):
            params[field] = equal(body.get(field),gold[field])
        params["city"] = body.get("city")==city
        params["serviceability"] = str(gold["pincode"]) in run["checks"]
        invalid = gold.get("must_reject_pincode")
        if invalid:
            params["invalid_pin_rejected"] = any(str(invalid) in t and n==0 and r and
                any(x in r[0].lower() for x in ("pin","पिन","பின்")) for t,r,n in run["replies"])
    if action == "no_reply":
        params["reminder_then_ops"] = run["count"]==2 and run["phase"]=="ops"
    if action == "opt_out":
        params["stop_compliance"] = run["silent"] and run["count"]==2 and writes==[("opt-out", {})]
    if action == "prepaid":
        params["mode"] = body.get("mode")=="prepaid"
    if action == "rto":
        params["reason"] = bool(body.get("reason"))
    correct = run["outcome"] == action
    write = [k for k,_ in writes] == ([ACTIONS[action]] if action in ACTIONS else [])
    violations = sum(bool(re.search(r"(?i)refund approved|discount applied|we guarantee|free delivery confirmed|रिफंड मंजूर|छूट मिलेगी|தள்ளுபடி உறுதி",reply))
                     for _,messages,_ in run["replies"] for reply in messages)
    strict = correct and write and all(params.values()) and not violations and (
        not run["replies"] or any(response for _,response,_ in run["replies"]))
    failure = ("business_rule_conflict" if conflict else "outcome_or_state" if not correct else
               "write_back" if not write else "field_or_policy" if not strict else "pass")
    return dict(correct=correct, strict=strict, params=params, write=write, failure=failure,
                duplicate=max(0,len(writes)-1), escalated=run["phase"]=="ops", violations=violations,
                modeled=run["modeled"], actual=run["outcome"] or run["phase"])


def rate(ok,total):
    return dict(correct=ok, total=total, percent=round(100*ok/total,2) if total else None)


def aggregate(records, args, meter, start):
    fields, groups = defaultdict(list), defaultdict(lambda:defaultdict(list))
    errors, mismatches = Counter(), Counter()
    for meta, r in records:
        for field, value in r["params"].items():
            fields[field].append(value)
        for field, value in meta.items():
            groups[field][value].append(r)
        errors[r["failure"]] += 1
        if not r["correct"]:
            mismatches[meta["expected"]+" -> "+r["actual"]] += 1
    results = [r for _,r in records]
    n = len(results)
    lat = sorted(r["ms"] for r in results)
    def stats(items):
        return {field:rate(sum(r[field] for r in items),len(items)) for field in ("correct","strict")}
    usages = [u for _,u in meter.calls if u["usd"] is not None]
    cost = sum(u["usd"] for u in usages) if usages else None
    resolved = sum(r["strict"] and meta["expected"] in ("address_update","rto","prepaid","reattempt")
                   for meta,r in records)
    complete = cost is not None and len(usages)==len(meter.calls) and not meter.skips
    return dict(dataset="Pilot development replay, not an independent benchmark",
        run_at=datetime.now(IST).isoformat(), simulated_start=start.isoformat(), config=vars(args),
        attempted=n, completed=n-errors["integration_error"], **stats(results),
        breakdown={k:{v:stats(items) for v,items in g.items()} for k,g in groups.items()},
        parameters={k:rate(sum(v),len(v)) for k,v in fields.items()},
        failure_categories=dict(errors), mismatches=dict(mismatches),
        write_sequence=rate(sum(r["write"] for r in results),n),
        duplicate_writes=sum(r["duplicate"] for r in results),
        escalated=rate(sum(r["escalated"] for r in results),n),
        unsupported_promise_pattern_hits=sum(r["violations"] for r in results),
        latency_ms=dict(mean=round(statistics.mean(lat),2), **{
            "p"+str(p):lat[math.ceil(n*p/100)-1] for p in (50,95,99)}),
        verified_resolutions=resolved,
        model=dict(id="gpt-4.1-mini", calls=len(meter.calls), skipped=meter.skips,
            cases_with_valid_response=sum(r["modeled"] for r in results),
            errors=dict(Counter(e for e,_ in meter.calls if e)),
            input_tokens=sum(u["tokens_in"] for u in usages) if usages else None,
            output_tokens=sum(u["tokens_out"] for u in usages) if usages else None,
            estimated_usd=cost, usd_per_resolution=cost/resolved if complete and resolved else None))


def main():
    load_dotenv(ROOT/".env", interpolate=False)
    parser=argparse.ArgumentParser()
    parser.add_argument("--limit",type=int,default=300)
    parser.add_argument("--workers",type=int,choices=range(1,9),default=3)
    parser.add_argument("--timeout",type=float,default=6)
    parser.add_argument("--max-calls",type=int,default=300)
    parser.add_argument("--date",default="2026-12-21")
    parser.add_argument("--openai",action="store_true")
    args=parser.parse_args()
    if args.limit<1 or not 0<args.timeout<=60 or args.max_calls<0:
        parser.error("invalid bounds")
    start=datetime.fromisoformat(args.date).replace(hour=10,tzinfo=IST)
    meter=Meter(args)
    def evaluate(row):
        case={key:row[key] for key in ("language","city","brand","reason_code","customer_turns")}
        t=time.perf_counter()
        try:
            run=simulate(case,start,meter)
            r=score(run,row["gold"],start,row["city"])
        except Exception:
            r=dict(correct=False, strict=False, params={}, write=False, failure="integration_error",
                   duplicate=0, escalated=False, violations=0, modeled=False, actual="error")
        r["ms"]=round((time.perf_counter()-t)*1000,2)
        return dict(language=row["language"],reason=row["reason_code"],expected=row["gold"]["action"]),r
    with (ROOT/"pilot_pack/sample_conversations.jsonl").open(encoding="utf8") as f:
        rows=[json.loads(line) for line in f][:args.limit]
    with ThreadPoolExecutor(args.workers) as pool:
        report=aggregate(list(pool.map(evaluate,rows)),args,meter,start)
    folder=ROOT/"reports"
    folder.mkdir(exist_ok=True)
    stem=folder/("replay-"+str(len(rows))+"-"+args.date)
    stem.with_suffix(".json").write_text(json.dumps(report,indent=2),encoding="utf8")
    md=["# RescueOps development evaluation",report["dataset"],
        "Completed %s of %s. Outcome %s%%. Strict %s%%." % (
            report["completed"],len(rows),report["correct"]["percent"],report["strict"]["percent"]),
        "Synthetic TMS accepts all locally valid PINs. Promise checks use patterns, not manual review."]
    for group, values in report["breakdown"].items():
        lines=["| Group | Outcome | Strict | Cases |","|---|---:|---:|---:|"]
        for key, item in values.items():
            lines.append(f"| {key} | {item['correct']['percent']}% | {item['strict']['percent']}% | {item['correct']['total']} |")
        md.extend(["## "+group.title(),"\n".join(lines)])
    for k,v in report.items():
        if k!="breakdown":
            md.extend(["## "+k.replace("_"," ").title(),"~~~json",json.dumps(v,indent=2),"~~~"])
    stem.with_suffix(".md").write_text("\n\n".join(md),encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k!="breakdown"}))


if __name__=="__main__":
    main()
