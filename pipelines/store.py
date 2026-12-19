"""One ordered log per SQLite file. A commit covers raw input, derived rows and cursor."""

import hashlib
import json
import sqlite3
import time

from agents.investigation import detect
from pipelines.quality import validate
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
CREATE TABLE IF NOT EXISTS runtime(id INTEGER PRIMARY KEY,mode TEXT NOT NULL);
INSERT OR IGNORE INTO runtime VALUES(1,'offline');
CREATE TABLE IF NOT EXISTS publication_error(id INTEGER PRIMARY KEY, reason TEXT);
CREATE TABLE IF NOT EXISTS heartbeat(id INTEGER PRIMARY KEY, pulse INTEGER);
CREATE TABLE IF NOT EXISTS outbox(offset INTEGER PRIMARY KEY,tick INTEGER,profile TEXT,raw TEXT);
CREATE TABLE IF NOT EXISTS runs(first_offset INTEGER PRIMARY KEY, last_offset INTEGER, tick INTEGER, received INTEGER, beam_ok INTEGER, rejects INTEGER, elapsed_ms REAL);
CREATE TABLE IF NOT EXISTS spark_gold(start INTEGER,route TEXT,events INTEGER,lag_sum INTEGER,delay_sum INTEGER,p95_delay INTEGER,occupancy REAL,PRIMARY KEY(start,route));
CREATE TABLE IF NOT EXISTS changes(start INTEGER PRIMARY KEY);
CREATE TRIGGER IF NOT EXISTS dirty_insert AFTER INSERT ON silver BEGIN
 INSERT OR IGNORE INTO changes VALUES(NEW.ts/300*300);
 DELETE FROM spark_gold WHERE start=NEW.ts/300*300;
END;
CREATE VIEW IF NOT EXISTS serving AS SELECT g.*,s.p95_delay,s.occupancy,
 CASE WHEN s.route IS NULL THEN 'SQL' ELSE 'Spark' END AS engine,
 COALESCE(s.events,g.events) AS verified_events, COALESCE(s.lag_sum,g.lag_sum) AS verified_lag, COALESCE(s.delay_sum,g.delay_sum) AS verified_delay
 FROM gold g LEFT JOIN spark_gold s USING(start,route);
CREATE TABLE IF NOT EXISTS investigation_log(
 id INTEGER PRIMARY KEY, tick INTEGER NOT NULL, incident INTEGER,
 created TEXT DEFAULT CURRENT_TIMESTAMP, mode TEXT, report TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS recovered_duplicates(offset INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS audit(tick INTEGER, action TEXT, target INTEGER);
"""


def encode(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False)


def open_store(path=":memory:"):
    db = sqlite3.connect(path, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=10000")
    db.execute("PRAGMA journal_mode=WAL")
    db.executescript(SCHEMA)
    if db.execute("select count(*) from changes").fetchone()[0] == 0:
        db.execute(
            "INSERT OR IGNORE INTO changes SELECT DISTINCT start FROM gold WHERE start NOT IN (SELECT start FROM spark_gold)"
        )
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
            if not row or row[0] not in (raw, digest(raw)):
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
    outcome = promote(db, e, raw)
    if outcome == "duplicate":
        db.execute("INSERT INTO recovered_duplicates VALUES(?)", (offset,))
    return outcome


def repair_positions(db):
    """Only recover missing longitude on known seed-71 simulated vehicles."""
    repaired = 0
    with db:
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        for i, raw in db.execute(
            "SELECT offset, raw FROM dlq JOIN bronze USING(offset) WHERE corrected IS NULL AND reason='rejected'"
        ):
            try:
                e = json.loads(raw)
            except ValueError:
                continue
            if (
                not isinstance(e, dict)
                or e.get("lon") is not None
                or not str(e.get("event_id")).startswith("71:")
                or type(e.get("event_sec")) is not int
                or not isinstance(e.get("vehicle_id"), str)
                or e.get("vehicle_id") not in {v["id"] for v in FLEET}
            ):
                continue
            v = next(v for v in FLEET if v["id"] == e["vehicle_id"])
            original = vehicle(v, (e["event_sec"] - BASE) // 30)
            if original["event_id"] != e["event_id"]:
                continue
            e["lon"] = original["lon"]
            try:
                valid(e)
            except (ValueError, KeyError, TypeError, OverflowError):
                continue
            recover(db, i, encode(e))
            db.execute(
                "INSERT INTO audit VALUES(?,'restore GPS',?)", (state(db)["tick"], i)
            )
            repaired += 1
    return repaired


def advance(db, profile=None, *, lines=None, expected_tick=None):
    start = time.perf_counter()
    with db:
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        s = state(db)
        tick = s["tick"] + 1
        profile = profile or s["profile"]
        if expected_tick is not None and tick != expected_tick:
            raise ValueError("tick conflict")
        if (
            lines is None
            and db.execute("select mode from runtime").fetchone()[0] != "offline"
        ):
            raise ValueError("external writer owns this store")
        rows = (
            list(lines)
            if lines is not None
            else list(map(encode, batch(tick, profile)))
        )
        counts = append(db, s["offset"], rows)
        return record_tick(db, tick, profile, rows, counts, start)


def record_tick(db, tick, profile, rows, counts, start):
    ts = BASE + tick * 30
    facts = [
        json.loads(r[0]) for r in db.execute("SELECT raw FROM silver WHERE ts=?", (ts,))
    ]
    m = dict(
        tick=tick,
        events=len(rows),
        vehicles=len(facts),
        riders=sum(e["passengers"] for e in facts),
        ontime=round(
            100 * sum(e["delay"] <= 180 for e in facts) / max(1, len(facts)), 1
        ),
        delay=max((e["delay"] for e in facts), default=0),
        load=max(
            (round(100 * e["passengers"] / e["capacity"]) for e in facts), default=0
        ),
        max_lag_seconds=max((e["ingest_sec"] - ts for e in facts), default=0),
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
        if not facts:
            break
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


def digest(raw):
    return "sha256:" + hashlib.sha256(raw.encode()).hexdigest()


def expire(db, ticks):
    """Expire payloads on the event clock. Keep keys, aggregates and unresolved DLQ evidence."""
    if ticks < 120:
        raise ValueError("retain at least an hour")
    cut = state(db)["tick"] - ticks
    if cut < 0:
        return
    cutoff = BASE + cut * 30
    db.create_function("digest", 1, digest)
    db.execute("delete from timeline where tick<=?", (cut,))
    db.execute("delete from investigation_log where tick<=?", (cut,))
    db.execute("delete from incidents where last_seen<=? and status='closed'", (cut,))
    db.execute("update silver set raw=NULL where ts<=? and raw is not null", (cutoff,))
    db.execute(
        """update bronze set raw=digest(raw) where raw not like 'sha256:%'
    and offset not in (select offset from dlq where corrected is null)
    and json_extract(case when json_valid(raw) then raw else '{}' end,'$.event_sec')<=?""",
        (cutoff,),
    )
    db.execute(
        "update dlq set corrected='archived' where corrected is not null and offset in (select offset from bronze where raw like 'sha256:%')"
    )


def reconcile(db):
    counts = dict(db.execute("select status,count(*) from bronze group by status"))
    silver = db.execute("select count(*) from silver").fetchone()[0]
    gold = db.execute(
        "select coalesce(sum(verified_events),0) from serving"
    ).fetchone()[0]
    pending = db.execute("select count(*) from dlq where corrected is null").fetchone()[
        0
    ]
    recovered_duplicates = db.execute(
        "select count(*) from recovered_duplicates"
    ).fetchone()[0]
    bronze = sum(counts.values())
    errors = db.execute("""with facts as (select ts/300*300 start,route,count(*) n,sum(lag) lag_sum,sum(delay) delay_sum from silver group by 1,2)
      select count(*) from facts f full outer join serving s using(start,route)
      where f.n is not s.verified_events or f.lag_sum is not s.verified_lag or f.delay_sum is not s.verified_delay""").fetchone()[
        0
    ]
    reasons = []
    if errors:
        reasons.append(f"Rebuild {errors} windows with mismatched counts or sums")
    if bronze != state(db)["offset"]:
        reasons.append("Check Bronze offsets against the checkpoint")
    if bronze != silver + pending + counts.get("duplicate", 0) + recovered_duplicates:
        reasons.append("Check duplicates and unresolved quarantine against Silver")
    issue = db.execute("select reason from publication_error").fetchone()
    invalid = None
    # A clean bucket must have a complete Spark snapshot, even if all its rows were lost.
    starts = [
        r[0]
        for r in db.execute(
            "select start from gold where start not in (select start from changes) union select start from spark_gold"
        )
    ]
    try:
        if starts:
            validate(
                db, [tuple(r) for r in db.execute("select * from spark_gold")], starts
            )
    except ValueError as exc:
        invalid = str(exc)
        reasons.append(invalid + ". Refresh the affected Spark interval.")
    return dict(
        bronze=bronze,
        silver=silver,
        gold=gold,
        pending=pending,
        errors=errors + int(bool(invalid)),
        matched=not reasons and silver == gold,
        reasons=reasons,
        invalid_spark=bool(invalid),
        last_failure=issue[0] if issue else None,
    )
