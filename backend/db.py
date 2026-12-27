import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            if db.execute("PRAGMA user_version").fetchone()[0] > 3:
                raise RuntimeError("unsupported database version")
            db.executescript("""
                PRAGMA journal_mode=WAL;
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS events(
                    tenant TEXT, ndr TEXT, awb TEXT, body TEXT,
                    PRIMARY KEY(tenant, ndr));
                CREATE TABLE IF NOT EXISTS timeline(
                    id INTEGER PRIMARY KEY, tenant TEXT, awb TEXT, at REAL,
                    event TEXT, ref TEXT, UNIQUE(tenant,awb,ref));
                CREATE TABLE IF NOT EXISTS operations(
                    tenant TEXT, id TEXT, awb TEXT, kind TEXT, payload TEXT,
                    idem TEXT UNIQUE NOT NULL, state TEXT, PRIMARY KEY(tenant,id),
                    UNIQUE(tenant,awb,kind,payload));
                DROP INDEX IF EXISTS pending;
                CREATE UNIQUE INDEX pending ON operations(tenant,awb)
                    WHERE state IN ('sending','unknown') AND kind!='opt-out';
                CREATE TABLE IF NOT EXISTS chats(
                    id TEXT PRIMARY KEY, tenant TEXT, awb TEXT, contact TEXT, scope TEXT,
                    secret BLOB, state TEXT, phase TEXT, outcome TEXT, due REAL, reminded INTEGER DEFAULT 0,
                    UNIQUE(tenant,awb,scope));
                CREATE TABLE IF NOT EXISTS messages(
                    id INTEGER PRIMARY KEY, chat TEXT REFERENCES chats(id), at REAL,
                    role TEXT, text TEXT, external_id TEXT, UNIQUE(chat,external_id));
                CREATE TABLE IF NOT EXISTS suppression(
                    tenant TEXT, contact TEXT, chat TEXT, synced INTEGER DEFAULT 0,
                    PRIMARY KEY(tenant,contact));
                CREATE TABLE IF NOT EXISTS usage(
                    chat TEXT, at REAL, model TEXT, tokens_in INTEGER, tokens_out INTEGER,
                    ms INTEGER, usd REAL, valid INTEGER);
                CREATE UNIQUE INDEX IF NOT EXISTS booking ON operations(tenant,awb) WHERE kind='reattempt' AND state!='rejected';
                CREATE TABLE IF NOT EXISTS requests(tenant TEXT, at REAL);
                CREATE INDEX IF NOT EXISTS by_shipment ON timeline(tenant,awb,at);
                CREATE INDEX IF NOT EXISTS by_chat ON messages(chat,id);
                CREATE INDEX IF NOT EXISTS by_awb ON events(tenant,awb);
                CREATE TABLE IF NOT EXISTS sync(
                    tenant TEXT PRIMARY KEY, page INTEGER DEFAULT 1, cooldown REAL DEFAULT 0);
            """)
            if db.execute("PRAGMA user_version").fetchone()[0] < 2:
                db.execute("ALTER TABLE timeline ADD COLUMN source_at TEXT")
            db.execute("PRAGMA user_version=3")

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    @staticmethod
    def record(db, tenant, awb, event, ref=None, source_at=None):
        db.execute("""INSERT OR IGNORE INTO timeline(tenant,awb,at,event,ref,source_at)
                      VALUES(?,?,?,?,?,?)""", (tenant, awb, time.time(), event, ref, source_at))

    def ingest(self, tenant, rows, next_page):
        with self.transaction() as db:
            for row in rows:
                db.execute("INSERT OR IGNORE INTO events VALUES(?,?,?,?)",
                           (tenant, row["ndr_id"], row["awb"], json.dumps(row)))
                self.record(db, tenant, row["awb"], "ndr.created", "ndr:" + row["ndr_id"],
                            row.get("attempted_at"))
            db.execute("""INSERT INTO sync(tenant,page) VALUES(?,?)
                          ON CONFLICT(tenant) DO UPDATE SET page=excluded.page""",
                       (tenant, next_page or 1))

    def timeline(self, tenant, awb):
        with self.transaction() as db:
            return [dict(r) for r in db.execute(
                "SELECT at,source_at,event,ref FROM timeline WHERE tenant=? AND awb=? ORDER BY id",
                (tenant, awb))]

    def reserve(self, tenant, clock):
        with self.transaction() as db:
            now = clock()
            db.execute("DELETE FROM requests WHERE at<=?", (now - 60,))
            row = db.execute("SELECT cooldown FROM sync WHERE tenant=?", (tenant,)).fetchone()
            if row and row[0] > now:
                return row[0] - now
            count, oldest = db.execute(
                "SELECT count(*),min(at) FROM requests WHERE tenant=?", (tenant,)).fetchone()
            if count >= 30:
                return max(.001, oldest + 60 - now)
            db.execute("INSERT INTO requests VALUES(?,?)", (tenant, now))
            return 0

    def defer(self, tenant, until):
        with self.transaction() as db:
            db.execute("""INSERT INTO sync(tenant,cooldown) VALUES(?,?)
                          ON CONFLICT(tenant) DO UPDATE SET cooldown=max(cooldown,excluded.cooldown)""",
                       (tenant, until))

