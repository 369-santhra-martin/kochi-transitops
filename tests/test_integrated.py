import json
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api import create_app
from pipelines.gold import publish
from pipelines.integrated import commit, prepare
from pipelines.store import advance, append, expire, open_store, reconcile, state


class Integrated(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = str(Path(root.name) / "source.db")
        self.db = open_store(self.path)
        self.addCleanup(self.db.close)

    def test_restart(self):
        rows = prepare(self.db, 2)
        with closing(open_store(self.path)) as db:
            self.assertEqual(prepare(db, 1), rows)
            part = [(*r, True) for r in rows]
            with self.assertRaises(ValueError):
                commit(db, part[:-1], len(rows), time.perf_counter())
            with patch("pipelines.integrated.record_tick", side_effect=RuntimeError):
                with self.assertRaises(RuntimeError):
                    commit(db, part, len(rows), time.perf_counter())
            self.assertEqual(state(db)["offset"], 0)
            self.assertEqual(db.execute("select count(*) from silver").fetchone()[0], 0)
            self.assertEqual(prepare(db, 1), rows)
            self.assertTrue(
                commit(db, part, len(rows) * 2, time.perf_counter())["matched"]
            )
            with self.assertRaises(ValueError):
                commit(db, part, len(rows), time.perf_counter())
        with TestClient(create_app(self.path)) as client:
            data = client.get("/api/state").json()
            self.assertEqual(
                (data["mode"], data["state"]["tick"], data["gold"]),
                ("integrated", 1, 72),
            )

    def test_out_of_order(self):
        from pipelines.mobility import batch

        lines = [json.dumps(next(batch(t))) for t in (20, 19, 14, 2, 19)]
        with self.db:
            counts = append(self.db, 0, lines)
        self.assertEqual(
            [counts[k] for k in ("accepted", "late", "duplicate")], [3, 1, 1]
        )
        self.assertTrue(reconcile(self.db)["matched"])

    def test_stale_spark(self):
        advance(self.db)
        rows = [(*r, 0, 0.5) for r in self.db.execute("select * from gold")]
        self.assertEqual(publish(self.db, rows, [rows[0][0]]), 5)
        advance(self.db)
        self.assertEqual(
            self.db.execute("select count(*) from spark_gold").fetchone()[0], 0
        )
        with self.assertRaises(ValueError):
            publish(self.db, rows, [rows[0][0]])

    def test_retention(self):
        for _ in range(121):
            advance(self.db)
        line = self.db.execute("select raw from bronze where offset=0").fetchone()[0]
        with self.db:
            expire(self.db, 120)
            self.assertEqual(append(self.db, 0, [line])["replayed"], 1)
        self.assertEqual(
            self.db.execute("select count(*) from timeline").fetchone()[0], 120
        )
        self.assertTrue(reconcile(self.db)["matched"])

    def test_concurrent(self):
        with TestClient(create_app(self.path)) as c:

            def read(_):
                data = c.get("/api/state").json()
                self.assertEqual(data["state"]["offset"], data["balance"]["bronze"])
                self.assertTrue(data["balance"]["matched"])

            with ThreadPoolExecutor(6) as pool:
                results = list(pool.submit(read, i) for i in range(20))
                for _ in range(10):
                    advance(self.db)
                for r in results:
                    r.result()

    def test_invalid(self):
        with TestClient(create_app(self.path)) as c:
            headers = {"X-Transit": "console"}
            for body, status in [
                ({"question": "x" * 9000}, 413),
                ({"incident": 10**30, "question": "x"}, 422),
            ]:
                self.assertEqual(
                    c.post("/api/investigate", headers=headers, json=body).status_code,
                    status,
                )

    def test_ack_after_partial_repair_and_restart(self):
        from pipelines.mobility import batch
        from pipelines.store import recover

        old = json.dumps(next(batch(1)))
        with self.db:
            append(self.db, 0, [json.dumps(next(batch(70))), old, old])
            self.assertEqual(recover(self.db, 1, old), "accepted")
            self.assertEqual(recover(self.db, 2, old), "duplicate")
            self.assertTrue(reconcile(self.db)["matched"])

    def test_audit_persistence(self):
        with TestClient(create_app(self.path)) as c:
            seen = c.get("/api/state").json()
            i = seen["incidents"][0]["id"]
            r = c.post(
                "/api/investigate",
                json={"incident": i, "question": "nonpersisted-input"},
                headers={"X-Transit": "console"},
            )
            self.assertEqual(r.status_code, 200)
        with TestClient(create_app(self.path)) as c:
            entries = c.get("/api/investigations").json()
            self.assertEqual(entries[0]["incident"], i)
            recorded = c.get("/api/investigations/1")
            self.assertEqual(recorded.json(), r.json())
            self.assertNotIn("nonpersisted-input", recorded.text)
            self.assertEqual(c.get("/api/investigations/2").status_code, 404)
