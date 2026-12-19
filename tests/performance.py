"""Repeatable single-client performance probe. No external network calls."""

import statistics
import time
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from backend.api import create_app
from pipelines.store import append, batch, encode, open_store, state


def benchmark():
    lines = [encode(row) for i in range(300) for row in batch(i)]
    with TemporaryDirectory() as temp:
        path = Path(temp) / "probe.db"
        with closing(open_store(path)) as db:
            start = time.perf_counter()
            with db:
                counts = append(db, 0, lines)
            duration = time.perf_counter() - start
        with closing(open_store(path)) as db, db:
            assert append(db, 0, lines)["replayed"] == state(db)["offset"] == len(lines)
            assert (
                db.execute("select sum(events) from gold").fetchone()[0]
                == counts["accepted"]
            )
    with TestClient(create_app(":memory:")) as client:
        samples = []
        for _ in range(100):
            start = time.perf_counter()
            r = client.get("/api/state")
            assert r.status_code == 200
            samples.append((time.perf_counter() - start) * 1000)
    print(
        {
            "messages": len(lines),
            "messages_per_s": round(len(lines) / duration),
            "state_median_ms": round(statistics.median(samples), 2),
            "state_p95_ms": round(sorted(samples)[94], 2),
        }
    )


if __name__ == "__main__":
    benchmark()
