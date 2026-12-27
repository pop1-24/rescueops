import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Event, Thread

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .db import Store
from .tms import TMS

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", interpolate=False)
log = logging.getLogger("rescueops")


def poll_loop(store, key, interval, stop):
    def sleep(seconds):
        if stop.wait(seconds):
            raise InterruptedError

    client = TMS(store, key, sleep=sleep)
    try:
        while not stop.is_set():
            try:
                client.recover(stop.is_set)
                client.poll(stop.is_set)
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
    stop = Event()
    worker = None
    if key:
        interval = max(5, int(os.getenv("POLL_SECONDS", "60")))
        worker = Thread(target=poll_loop, args=(store, key, interval, stop), daemon=True)
        worker.start()
    app.state.worker = worker
    try:
        yield
    finally:
        stop.set()
        if worker:
            worker.join(timeout=10)


app = FastAPI(title="RescueOps", lifespan=lifespan)


@app.get("/health")
def health():
    try:
        with app.state.store.transaction() as db:
            db.execute("SELECT 1")
    except Exception:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    worker = app.state.worker
    return {"status": "ok", "poller": bool(worker and worker.is_alive())}
