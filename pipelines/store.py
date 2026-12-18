"""One ordered log per SQLite file. A commit covers raw input, derived rows and cursor."""

import json
import sqlite3
import time

from agents.investigation import detect
from pipelines.mobility import BASE, FLEET, ROUTES, batch, valid, vehicle

SCHEMA = """
CREATE TABLE IF NOT EXISTS checkpoint(id INTEGER PRIMARY KEY, offset INTEGER, high INTEGER, tick INTEGER, profile TEXT, speed INTEGER);
INSERT OR IGNORE INTO checkpoint VALUES(1,0,NULL,-1,'mixed',1);
CREATE TABLE IF NOT EXISTS bronze(offset INTEGER PRIMARY KEY, raw TEXT, status TEXT);
CREATE INDEX IF NOT EXISTS status_counts ON bronze(status);
CREATE TABLE IF NOT EXISTS dlq(offset INTEGER PRIMARY KEY, reason TEXT, corrected TEXT);
CREATE TABLE IF NOT EXISTS dim_route(route TEXT PRIMARY KEY, mode TEXT, corridor TEXT);
CREATE TABLE IF NOT EXISTS dim_vehicle(vehicle TEXT PRIMARY KEY, route TEXT, capacity INTEGER);
CREATE TABLE IF NOT EXISTS silver(event_id TEXT PRIMARY KEY, vehicle TEXT, route TEXT, ts INTEGER, lag INTEGER, delay INTEGER, passengers INTEGER, raw TEXT);
CREATE INDEX IF NOT EXISTS latest ON silver(ts,route);
CREATE TABLE IF NOT EXISTS gold(start INTEGER, route TEXT, events INTEGER, lag_sum INTEGER, delay_sum INTEGER, PRIMARY KEY(start,route));
CREATE TABLE IF NOT EXISTS timeline(tick INTEGER PRIMARY KEY, metrics TEXT, runtime REAL);
CREATE TABLE IF NOT EXISTS incidents(id INTEGER PRIMARY KEY, code TEXT, opened INTEGER, last_seen INTEGER, status TEXT, metrics TEXT);
CREATE TABLE IF NOT EXISTS audit(tick INTEGER, action TEXT, target INTEGER);
"""


def encode(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False)


def open_store(path=":memory:"):
    db = sqlite3.connect(path, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    with db:
        db.executemany(
            "INSERT OR IGNORE INTO dim_route VALUES(?,?,?)",
            [(k, *v[:2]) for k, v in ROUTES.items()],
        )
        db.executemany(
            "INSERT OR IGNORE INTO dim_vehicle VALUES(?,?,?)",
            [(v["id"], v["route"], v["capacity"]) for v in FLEET],
        )
    return db


def state(db):
    return dict(db.execute("select * from checkpoint").fetchone())


def promote(db, e, raw):
    t = e["event_sec"]
    lag = e["ingest_sec"] - t
    if not db.execute(
        "INSERT OR IGNORE INTO silver VALUES(?,?,?,?,?,?,?,?)",
        (
            e["event_id"],
            e["vehicle_id"],
            e["route_id"],
            t,
            lag,
            e["delay"],
            e["passengers"],
            raw,
        ),
    ).rowcount:
        return "duplicate"
    db.execute(
        """INSERT INTO gold VALUES(?,?,1,?,?) ON CONFLICT(start,route) DO UPDATE SET
        events=events+1,lag_sum=lag_sum+excluded.lag_sum,delay_sum=delay_sum+excluded.delay_sum""",
        (t // 300 * 300, e["route_id"], lag, e["delay"]),
    )
    return "accepted"


def append(db, offset, lines):
    """Caller owns transaction. Watermark is the highest event time less two minutes."""
    s = state(db)
    cursor = s["offset"]
    high = s["high"]
    if not 0 <= offset <= cursor:
        raise ValueError("offset gap")
    counts = dict(accepted=0, duplicate=0, rejected=0, late=0, replayed=0)
    for i, raw in enumerate(lines, offset):
        if i < cursor:
            row = db.execute("select raw from bronze where offset=?", (i,)).fetchone()
            if not row or row[0] != raw:
                raise ValueError("payload conflict")
            counts["replayed"] += 1
            continue
        try:
            e = valid(json.loads(raw))
        except (ValueError, KeyError, TypeError, OverflowError):
            status = "rejected"
        else:
            t = e["event_sec"]
            if db.execute(
                "SELECT 1 FROM silver WHERE event_id=?", (e["event_id"],)
            ).fetchone():
                status = "duplicate"
            elif high is not None and t // 300 * 300 + 300 <= high - 120:
                status = "late"
            else:
                status = promote(db, e, raw)
            high = max(high or 0, t)
        db.execute("INSERT INTO bronze VALUES(?,?,?)", (i, raw, status))
        if status in ("late", "rejected"):
            db.execute("INSERT INTO dlq VALUES(?,?,NULL)", (i, status))
        counts[status] += 1
        cursor += 1
    db.execute("UPDATE checkpoint SET offset=?, high=?", (cursor, high))
    return counts


def recover(db, offset, raw):
    e = valid(json.loads(raw))
    source = db.execute("SELECT raw FROM bronze WHERE offset=?", (offset,)).fetchone()
    if not source:
        raise ValueError("unknown offset")
    try:
        original = json.loads(source[0])
    except ValueError:
        original = None
    if (
        isinstance(original, dict)
        and original.get("event_id")
        and original["event_id"] != e["event_id"]
    ):
        raise ValueError("event identity changed")
    if not db.execute(
        "UPDATE dlq SET corrected=? WHERE offset=? AND corrected IS NULL", (raw, offset)
    ).rowcount:
        raise ValueError("unknown or recovered offset")
    return promote(db, e, raw)


def repair_positions(db):
    """Only recover missing longitude on known seed-71 simulated vehicles."""
    repaired = 0
    with db:
        for i, raw in db.execute(
            "SELECT offset, raw FROM dlq JOIN bronze USING(offset) WHERE corrected IS NULL AND reason='rejected'"
        ):
            e = json.loads(raw)
            v = next(v for v in FLEET if v["id"] == e["vehicle_id"])
            e["lon"] = vehicle(v, (e["event_sec"] - BASE) // 30)["lon"]
            recover(db, i, encode(e))
            db.execute(
                "INSERT INTO audit VALUES(?,'restore GPS',?)", (state(db)["tick"], i)
            )
            repaired += 1
    return repaired


def advance(db, profile=None):
    start = time.perf_counter()
    with db:
        s = state(db)
        tick = s["tick"] + 1
        profile = profile or s["profile"]
        rows = list(batch(tick, profile))
        counts = append(db, s["offset"], map(encode, rows))
        ts = BASE + tick * 30
        facts = [
            json.loads(r[0])
            for r in db.execute("SELECT raw FROM silver WHERE ts=?", (ts,))
        ]
        m = dict(
            tick=tick,
            events=len(rows),
            vehicles=len(facts),
            riders=sum(e["passengers"] for e in facts),
            ontime=round(
                100 * sum(e["delay"] <= 180 for e in facts) / max(1, len(facts)), 1
            ),
            delay=max(e["delay"] for e in facts),
            load=max(round(100 * e["passengers"] / e["capacity"]) for e in facts),
            max_lag_seconds=max(e["ingest_sec"] - ts for e in facts),
            source_heartbeat=bool(facts),
            parse_errors=counts["rejected"],
            duplicates=counts["duplicate"],
            late=counts["late"],
        )
        for field, key in [
            ("delay", "delay"),
            ("load", "passengers"),
            ("max_lag_seconds", "ingest_sec"),
        ]:
            m[field + "_route"] = max(
                facts, key=lambda e: e[key] / (e["capacity"] if field == "load" else 1)
            )["route_id"]
        active = detect(m)
        for id_, code in db.execute(
            "SELECT id,code FROM incidents WHERE status!='closed'"
        ).fetchall():
            if code not in active:
                db.execute("UPDATE incidents SET status='closed' WHERE id=?", (id_,))
            else:
                db.execute(
                    "UPDATE incidents SET last_seen=?,metrics=? WHERE id=?",
                    (tick, encode(m), id_),
                )
                active.remove(code)
        for code in active:
            db.execute(
                "INSERT INTO incidents(code,opened,last_seen,status,metrics) VALUES(?,?,?,'open',?)",
                (code, tick, tick, encode(m)),
            )
        db.execute("UPDATE checkpoint SET tick=?,profile=?", (tick, profile))
        db.execute(
            "INSERT INTO timeline VALUES(?,?,?)",
            (tick, encode(m), round((time.perf_counter() - start) * 1000, 3)),
        )
    return m
