"""Single-process loopback console. Simulation time advances independently of browser requests."""

import asyncio
import json
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from agents.evaluate import evaluate
from agents.investigation import BOOK, investigate
from agents.provider import gemini
from pipelines.mobility import BASE, PROFILES, ROUTES
from pipelines.store import advance, open_store, repair_positions, state

log = logging.getLogger("uvicorn.error")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Control(Input):
    profile: str
    speed: Literal[0, 1, 2, 4]


class Question(Input):
    question: str = Field(min_length=1, max_length=500, pattern=r"\S")
    incident: int | None = None


class Approval(Input):
    approved: Literal[True]
    incident: int | None = None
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
    return dict(
        state=s,
        base=BASE,
        profiles=PROFILES,
        series=series,
        vehicles=vehicles,
        routes=ROUTES,
        incidents=incidents,
        evaluation=evaluation,
        assistant=os.getenv("TRANSIT_MODEL", "offline"),
        counts=dict(db.execute("select status,count(*) from bronze group by status")),
        pending=db.execute(
            "select count(*) from dlq where corrected is null"
        ).fetchone()[0],
        gold=db.execute("select sum(events) from gold").fetchone()[0],
        windows=[
            dict(r)
            for r in db.execute("select * from gold order by start desc,route limit 60")
        ],
        audit=[
            dict(r)
            for r in db.execute("select * from audit order by rowid desc limit 15")
        ],
    )


evaluation = evaluate()


def create_app(path=None):
    lock = threading.RLock()

    @asynccontextmanager
    async def lifespan(app):
        nonlocal db
        db = open_store(path or os.getenv("TRANSIT_DB", "lagoon.db"))
        while state(db)["tick"] < 115:
            advance(db)

        async def simulate():
            elapsed = 0
            while True:
                await asyncio.sleep(0.25)
                with lock:
                    elapsed += state(db)["speed"]
                    if elapsed >= 16:
                        elapsed -= 16
                        advance(db)

        task = asyncio.create_task(simulate())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            db.close()

    db = None
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method == "POST" and (
            request.headers.get("x-transit") != "console"
            or request.headers.get("content-type") != "application/json"
        ):
            return JSONResponse({"detail": "Console JSON required"}, 403)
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

    @app.get("/api/state")
    def get():
        with lock:
            return snapshot(db)

    @app.post("/api/control")
    def control(c: Control):
        if c.profile not in PROFILES:
            raise HTTPException(422, "Unknown scenario")
        with lock, db:
            db.execute("update checkpoint set speed=?,profile=?", (c.speed, c.profile))
            return snapshot(db)

    @app.post("/api/investigate")
    def ask(q: Question):
        with lock:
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
        try:
            return investigate(
                m,
                history,
                logs,
                q.question,
                focus,
                gemini if os.getenv("TRANSIT_MODEL") == "gemini" else None,
            )
        except Exception as exc:
            log.warning(
                json.dumps({"event": "provider_failure", "type": type(exc).__name__})
            )
            raise HTTPException(
                502, "Model unavailable or unsupported evidence returned"
            ) from None

    @app.post("/api/approve")
    def approve(a: Approval):
        with lock, db:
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
                if a.offset != s["offset"] or s["speed"]:
                    raise HTTPException(
                        409, "Pause and review the current checkpoint first"
                    )
                repair_positions(db)
            return snapshot(db)

    dist = Path(__file__).resolve().parents[1] / "frontend/dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True))
    return app


app = create_app()
