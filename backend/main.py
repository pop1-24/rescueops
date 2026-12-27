import hashlib
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event, Thread

from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from fastapi.responses import JSONResponse

from .db import Store
from .tms import TMS, TmsError
from .engine import Engine
from .provider import OpenAI
from . import desk
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", interpolate=False)
log = logging.getLogger("rescueops")


def poll_loop(store, key, interval, stop, engine):
    def sleep(seconds):
        if stop.wait(seconds):
            raise InterruptedError

    client = TMS(store, key, sleep=sleep)
    try:
        while not stop.is_set():
            try:
                client.recover(stop.is_set)
                client.poll(stop.is_set, lambda event: engine.open(key, client.tenant, event))
            except InterruptedError:
                break
            except Exception:
                log.warning("TMS synchronization interrupted, retry scheduled")
            stop.wait(interval)
    finally:
        client.close()


@asynccontextmanager
async def lifespan(app):
    store = Store(ROOT / os.getenv("DATABASE_PATH", "data/rescueops.sqlite3"))
    app.state.store = store
    key = os.getenv("TMS_API_KEY")
    app.state.tenant = hashlib.sha256(key.encode()).hexdigest() if key else None
    stop = Event()
    worker = None
    secret = os.getenv("SESSION_KEY")
    if not secret:
        raise RuntimeError("Configure SESSION_KEY before startup")
    provider = OpenAI(os.environ["OPENAI_API_KEY"]) if os.getenv("OPENAI_API_KEY") else None
    engine = app.state.engine = Engine(store, secret, provider,
        reminder=max(1, int(os.getenv("REMINDER_SECONDS", "1800"))),
        escalation=max(1, int(os.getenv("ESCALATION_SECONDS", "1800"))))

    def timers():
        while not stop.wait(2):
            try:
                engine.tick()
            except Exception:
                log.warning("Timer check failed")

    timer = Thread(target=timers, daemon=True)
    timer.start()
    if key and os.getenv("POLL_ENABLED", "true").lower() == "true":
        interval = max(5, int(os.getenv("POLL_SECONDS", "60")))
        worker = Thread(target=poll_loop, args=(store, key, interval, stop, engine), daemon=True)
        worker.start()
    app.state.worker = worker
    try:
        yield
    finally:
        stop.set()
        timer.join(timeout=3)
        if worker:
            worker.join(timeout=10)


app = FastAPI(title="RescueOps", lifespan=lifespan)
app.include_router(desk.router)


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid")
    awb: str = Field(min_length=1, max_length=120, pattern=r"^[a-zA-Z0-9_-]+$")
    tms_api_key: SecretStr = Field(min_length=1, max_length=512)


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=3000)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Invalid request"}, status_code=422)


def evaluate(fn):
    if os.getenv("EVAL_ENABLED", "").lower() != "true":
        raise HTTPException(404)
    try:
        return fn()
    except LookupError:
        raise HTTPException(404) from None
    except TmsError:
        raise HTTPException(502, "TMS unavailable") from None
    except Exception:
        raise HTTPException(503, "Conversation unavailable") from None


@app.post("/api/eval/conversations")
def start(body: Start, request: Request):
    cid, replies = evaluate(lambda: request.app.state.engine.start(
        body.tms_api_key.get_secret_value(), body.awb, "eval"))
    return {"conversation_id": cid, "messages": [{"text": t} for t in replies]}


@app.post("/api/eval/conversations/{id}/messages")
def message(id: str, body: Turn, request: Request):
    replies = evaluate(lambda: request.app.state.engine.message(id, body.text, "eval"))
    return {"messages": [{"text": t} for t in replies]}


@app.get("/health")
def health():
    try:
        with app.state.store.transaction() as db:
            db.execute("SELECT 1")
    except Exception:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    worker = app.state.worker
    return {"status": "ok", "poller": bool(worker and worker.is_alive())}


if (ROOT / "frontend/dist/index.html").is_file():
    app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True), name="ui")
