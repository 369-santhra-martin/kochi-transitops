"""Single-process transit console. Simulation time advances independently of browser requests."""

import asyncio
import base64
import hmac
import json
import logging
import os
import re
import sqlite3
import threading
import time
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from agents.challenge import benchmark
from agents.evaluate import evaluate
from agents.evidence import samples_for
from agents.investigation import BOOK, investigate
from agents.provider import gemini
from pipelines.mobility import BASE, PROFILES, ROUTES
from pipelines.store import (
    advance,
    expire,
    open_store,
    reconcile,
    repair_positions,
    state,
)

log = logging.getLogger("uvicorn.error")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Control(Input):
    profile: str
    speed: Literal[0, 1, 2, 4]


class Question(Input):
    question: str = Field(min_length=1, max_length=500, pattern=r"\S")
    incident: int | None = Field(default=None, ge=1, le=2**63 - 1)


class Approval(Input):
    approved: Literal[True]
    incident: int | None = Field(default=None, ge=1, le=2**63 - 1)
    offset: int | None = None


def incident(row):
    r = dict(row)
    m = json.loads(r.pop("metrics"))
    signal, _, _, title, severity, *_ = BOOK[r["code"]]
    return {
        **r,
        "title": title,
        "severity": severity,
        "route": m.get(signal + "_route"),
        "value": m[signal],
    }


def snapshot(db):
    s = state(db)
    rows = db.execute("select * from timeline order by tick desc limit 120").fetchall()[
        ::-1
    ]
    series = [dict(json.loads(r["metrics"]), ms=r["runtime"]) for r in rows]
    vehicles = [
        json.loads(r[0])
        for r in db.execute(
            "select raw from silver where ts=? order by vehicle",
            (BASE + s["tick"] * 30,),
        )
    ]
    incidents = [
        incident(r)
        for r in db.execute(
            "select * from incidents order by status='closed',opened desc limit 60"
        )
    ]
    if not series:
        raise HTTPException(503, "Waiting for a committed batch")
    run = db.execute("select * from runs order by first_offset desc limit 1").fetchone()
    balance = reconcile(db)
    source = (
        "serving"
        if not balance["invalid_spark"]
        else """(select start,route,events verified_events,delay_sum verified_delay,lag_sum verified_lag,NULL p95_delay,NULL occupancy,'SQL' engine from gold)"""
    )
    return dict(
        in_flight=bool(db.execute("select 1 from outbox limit 1").fetchone()),
        worker=bool(
            db.execute("select 1 from heartbeat where pulse>unixepoch()-30").fetchone()
        ),
        mode=db.execute("select mode from runtime").fetchone()[0],
        run=dict(run) if run else None,
        balance=balance,
        spark_windows=0
        if balance["invalid_spark"]
        else db.execute("select count(*) from spark_gold").fetchone()[0],
        state=s,
        base=BASE,
        profiles=PROFILES,
        series=series,
        vehicles=vehicles,
        routes=ROUTES,
        incidents=incidents,
        evaluation=evaluation,
        challenge=challenge,
        assistant=os.getenv("TRANSIT_MODEL", "offline"),
        counts=dict(db.execute("select status,count(*) from bronze group by status")),
        pending=db.execute(
            "select count(*) from dlq where corrected is null"
        ).fetchone()[0],
        gold=db.execute("select sum(events) from gold").fetchone()[0],
        windows=[
            dict(r)
            for r in db.execute(f"""select start,route,verified_events events,verified_delay delay_sum,
                verified_lag lag_sum,p95_delay,occupancy,engine,
                round(1.0*verified_lag/verified_events - lag(1.0*verified_lag/verified_events) over(partition by start/86400,route order by start),2) lag_change
                from {source} order by start desc,route limit 60""")
        ],
        audit=[
            dict(r)
            for r in db.execute("select * from audit order by rowid desc limit 15")
        ],
    )


evaluation = evaluate()
challenge = benchmark()


def create_app(path=None):
    lock = threading.RLock()

    @asynccontextmanager
    async def lifespan(app):
        nonlocal db
        db = open_store(path or os.getenv("TRANSIT_DB", "lagoon.db"))
        retention = int(os.getenv("TRANSIT_RETENTION_TICKS", "2880"))
        if not 120 <= retention <= 172800:
            raise ValueError("Invalid retention interval")
        external = db.execute("select mode from runtime").fetchone()[0] == "integrated"
        if os.getenv("TRANSIT_MODE") == "integrated" and not external:
            db.close()
            raise RuntimeError(
                "Initialize this database with the integration worker first"
            )
        while not external and state(db)["tick"] < 115:
            advance(db)

        async def simulate():
            elapsed = 0
            while True:
                await asyncio.sleep(0.25)
                with lock:
                    elapsed += state(db)["speed"]
                    if elapsed >= 16:
                        elapsed -= 16
                        try:
                            m = advance(db)
                            if m["tick"] % 10 == 0:
                                with db:
                                    expire(db, retention)
                        except sqlite3.Error as err:
                            log.error(
                                json.dumps(
                                    dict(event="write_failure", kind=type(err).__name__)
                                )
                            )
                            raise

        task = None if external else asyncio.create_task(simulate())
        app.state.worker = task
        try:
            yield
        finally:
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            db.close()

    db = None
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    hosts = ["127.0.0.1", "localhost", "testserver"]
    host = os.getenv("TRANSIT_PREVIEW_HOST")
    if host:
        if not re.fullmatch(r"[A-Za-z0-9.-]+", host):
            raise ValueError("use an exact preview hostname")
        hosts.append(host)
    external_host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
    hosted = "RENDER" in os.environ or external_host is not None
    credential = None
    if hosted:
        if not external_host or not re.fullmatch(
            r"[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.onrender\.com", external_host
        ):
            raise RuntimeError("Expected Render's assigned onrender.com hostname")
        hosts = [external_host.lower()]
        password = os.getenv("TRANSIT_DEMO_PASSWORD", "")
        if not re.fullmatch(r"[!-~]{24,}", password):
            raise RuntimeError("Generate a strong TRANSIT_DEMO_PASSWORD in Render (24+ characters)")
        credential = base64.b64encode(("demo:" + password).encode("ascii"))
        if os.getenv("TRANSIT_MODEL", "offline") != "offline":
            raise RuntimeError("The Render demo requires offline investigations")

    @app.exception_handler(sqlite3.Error)
    async def unavailable(request, exc):
        log.error(json.dumps(dict(event="database_error", kind=type(exc).__name__)))
        return JSONResponse({"detail": "Store unavailable. Retry shortly."}, 503)

    from fastapi.exceptions import RequestValidationError

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "Invalid request fields"}, 422)

    @contextmanager
    def transaction(write=False):
        with lock, db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield

    @app.middleware("http")
    async def guard(request: Request, call_next):
        health = request.method in {"GET", "HEAD"} and request.scope["path"] == "/healthz"
        if credential is not None and not health:
            scheme, _, value = request.headers.get("authorization", "").partition(" ")
            if scheme.lower() != "basic" or not hmac.compare_digest(
                value.encode("latin-1"), credential
            ):
                return JSONResponse(
                    {"detail": "Sign in to the transit demo"},
                    status_code=401,
                    headers={
                        "WWW-Authenticate": 'Basic realm="Kochi TransitOps"',
                        "Cache-Control": "no-store",
                    },
                )
        if request.method == "POST" and (
            request.headers.get("x-transit") != "console"
            or request.headers.get("content-type") != "application/json"
        ):
            return JSONResponse({"detail": "Console JSON required"}, 403)
        if request.method == "POST":
            length = request.headers.get("content-length", "")
            if not length.isdecimal() or len(length) > 5 or int(length) > 8192:
                return JSONResponse({"detail": "Bounded request body required"}, 413)
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"
        )
        response.headers["Cache-Control"] = (
            "no-store" if request.url.path.startswith("/api") else "no-cache"
        )
        log.info(
            json.dumps(
                dict(
                    method=request.method,
                    path=request.url.path,
                    status=response.status_code,
                    ms=round((time.perf_counter() - start) * 1000, 2),
                )
            )
        )
        return response

    # Validate Host before issuing a login challenge or answering health checks.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts, www_redirect=False)

    @app.api_route("/healthz", methods=["GET", "HEAD"])
    def healthcheck():
        if app.state.worker and app.state.worker.done():
            raise HTTPException(503, "Simulation unavailable")
        with transaction():
            if not db.execute("SELECT 1 FROM checkpoint LIMIT 1").fetchone():
                raise HTTPException(503, "Store unavailable")
        return {"status": "ok"}

    @app.get("/api/state")
    def get():
        if app.state.worker and app.state.worker.done():
            raise HTTPException(503, "Simulation stopped. Check server logs.")
        with transaction():
            return snapshot(db)

    @app.post("/api/control")
    def control(c: Control):
        if c.profile not in PROFILES:
            raise HTTPException(422, "Unknown scenario")
        with transaction(True):
            db.execute("update checkpoint set speed=?,profile=?", (c.speed, c.profile))
            return snapshot(db)

    @app.get("/api/investigations")
    def history():
        with transaction():
            return [
                dict(r)
                for r in db.execute("""select id,tick,incident,created,mode,json_extract(report,'$.answer') answer
                from investigation_log order by id desc limit 30""")
            ]

    @app.get("/api/investigations/{entry}")
    def previous(entry: int):
        with transaction():
            if not 0 < entry < 2**63:
                raise HTTPException(404, "Unknown report")
            row = db.execute(
                "select report from investigation_log where id=?", (entry,)
            ).fetchone()
            if not row:
                raise HTTPException(404, "Report expired or unavailable")
            return json.loads(row[0])

    @app.post("/api/investigate")
    def ask(q: Question):
        with transaction():
            if q.incident is not None:
                r = db.execute(
                    "select * from incidents where id=?", (q.incident,)
                ).fetchone()
                if not r:
                    raise HTTPException(404, "Unknown incident")
                m = json.loads(r["metrics"])
                focus = r["code"]
                before = r["opened"]
            else:
                m = json.loads(
                    db.execute(
                        "select metrics from timeline order by tick desc limit 1"
                    ).fetchone()[0]
                )
                focus = None
                before = m["tick"]
            history = [
                dict(r)
                for r in db.execute(
                    "select code,opened,last_seen from incidents where opened<? order by opened desc limit 30",
                    (before,),
                )
            ]
            logs = [
                dict(r)
                for r in db.execute(
                    "select tick,runtime from timeline where tick<=? order by tick desc limit 3",
                    (m["tick"],),
                )
            ]
            logs.extend(
                dict(r)
                for r in db.execute(
                    "select * from audit where tick<=? order by rowid desc limit 3",
                    (m["tick"],),
                )
            )
            samples = samples_for(db, BASE + m["tick"] * 30)
            baseline = [
                json.loads(r[0])
                for r in db.execute(
                    "select metrics from timeline where tick<? order by tick desc limit 40",
                    (m["tick"],),
                )
            ]
            timeline = [
                dict(r)
                for r in db.execute(
                    "select tick,runtime,json_extract(metrics,'$.delay') as delay,json_extract(metrics,'$.max_lag_seconds') as lag from timeline where tick between ? and ? order by tick desc limit 12",
                    (min(before, m["tick"] - 4), m["tick"]),
                )
            ][::-1]
        try:
            result = investigate(
                m,
                history,
                logs,
                q.question,
                focus,
                gemini if os.getenv("TRANSIT_MODEL") == "gemini" else None,
                samples=samples,
                baseline=baseline,
            )
            result.update(timeline=timeline, tick=m["tick"], incident=q.incident)
            # Persist the evidence snapshot, never free-form operator prompts.
            with transaction(True):
                cursor = db.execute(
                    "insert into investigation_log(tick,incident,mode,report) values(?,?,?,?)",
                    (
                        m["tick"],
                        q.incident,
                        result["mode"],
                        json.dumps(result, allow_nan=False),
                    ),
                )
                db.execute(
                    "delete from investigation_log where id<=?",
                    (cursor.lastrowid - 200,),
                )
            return result
        except sqlite3.Error:
            raise
        except Exception as exc:
            log.warning(
                json.dumps({"event": "provider_failure", "type": type(exc).__name__})
            )
            raise HTTPException(
                502, "Model unavailable or unsupported evidence returned"
            ) from None

    @app.post("/api/approve")
    def approve(a: Approval):
        if (a.incident is None) == (a.offset is None):
            raise HTTPException(422, "Select exactly one action")
        with transaction(True):
            s = state(db)
            if a.incident is not None:
                if not db.execute(
                    "update incidents set status='acknowledged' where id=? and status='open'",
                    (a.incident,),
                ).rowcount:
                    raise HTTPException(409, "Incident is no longer open")
                db.execute(
                    "insert into audit values(?,'acknowledge',?)",
                    (s["tick"], a.incident),
                )
            else:
                if db.execute("select 1 from outbox limit 1").fetchone():
                    raise HTTPException(
                        409, "Finish the pending ingestion batch before recovery"
                    )
                if a.offset != s["offset"] or s["speed"]:
                    raise HTTPException(
                        409, "Pause and review the current checkpoint first"
                    )
                if not repair_positions(db):
                    raise HTTPException(
                        409, "No eligible missing GPS records at this checkpoint"
                    )
            return snapshot(db)

    dist = Path(__file__).resolve().parents[1] / "frontend/dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True))
    return app


app = create_app()
