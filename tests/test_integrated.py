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


def expected(db):
    return [
        tuple(r)
        for r in db.execute(
            """select ts/300*300,f.route,count(*),sum(lag),sum(delay),max(delay),1.0*sum(passengers)/sum(capacity) from silver f join dim_vehicle using(vehicle) group by 1,2"""
        )
    ]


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
        rows = expected(self.db)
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

    def test_corrupt_publications(self):
        advance(self.db)
        rows = expected(self.db)
        starts = [rows[0][0]]
        publish(self.db, rows, starts)

        def persisted():
            return [
                tuple(r)
                for r in self.db.execute("select * from spark_gold order by route")
            ]

        original = persisted()
        cases = [
            rows[:-1],
            rows + [rows[0]],
            [],
            [rows[0][:6]],
            [None],
            [(*rows[0][:5], -99, 1.8), *rows[1:]],
        ]
        for index, values in enumerate(
            (
                [1],
                ["unknown"],
                [100],
                [10000],
                [10000],
                [-99, 0.5, 99999],
                [1.8, -0.1, 0.001],
            )
        ):
            for value in [
                *values,
                None,
                False,
                "0",
                float("nan"),
                float("inf"),
                float("-inf"),
            ]:
                r = list(rows[0])
                r[index] = value
                cases.append([tuple(r), *rows[1:]])
        for bad in cases:
            with self.subTest(row=bad[:1]):
                with self.assertRaises(ValueError):
                    publish(self.db, bad, starts)
                self.assertEqual(persisted(), original)
                self.assertTrue(reconcile(self.db)["last_failure"])
        for invalid in [starts * 2, [*starts, starts[0] + 300], []]:
            with self.assertRaises(ValueError):
                publish(self.db, rows, invalid)
        publish(self.db, rows, starts)
        self.assertFalse(reconcile(self.db)["last_failure"])
        self.assertEqual(original, persisted())

    def test_api_hides_corruption_and_recovers(self):
        rows = prepare(self.db, 1)
        commit(self.db, [(*r, True) for r in rows], len(rows), time.perf_counter())
        valid = expected(self.db)
        starts = [valid[0][0]]
        with TestClient(create_app(self.path)) as client:
            publish(self.db, valid, starts)
            for sql in [
                "update spark_gold set occupancy=1.8",
                "update spark_gold set p95_delay=-99",
                "update spark_gold set occupancy=NULL",
                "delete from spark_gold where route='M1'",
                "delete from spark_gold",
            ]:
                with self.db:
                    self.db.execute(sql)
                data = client.get("/api/state").json()
                self.assertFalse(data["balance"]["matched"])
                self.assertTrue(data["balance"]["reasons"])
                self.assertTrue(
                    all(
                        w["occupancy"] is None
                        and w["p95_delay"] is None
                        and w["engine"] == "SQL"
                        for w in data["windows"]
                    )
                )
                publish(self.db, valid, starts)
                self.assertEqual(client.get("/api/state").json()["spark_windows"], 5)

    def test_discrete_percentile_and_capacity_bounds(self):
        for _ in range(10):
            advance(self.db)
        with self.db:
            self.db.execute("update silver set passengers=0")
            self.db.execute(
                "update silver set passengers=(select capacity from dim_vehicle v where v.vehicle=silver.vehicle) where route='M1'"
            )
        rows = expected(self.db)
        starts = [rows[0][0]]
        valid = []
        for r in rows:
            delays = [
                x[0]
                for x in self.db.execute(
                    "select delay from silver where route=? order by delay", (r[1],)
                )
            ]
            p95 = delays[(95 * len(delays) + 99) // 100 - 1]
            valid.append((*r[:5], p95, r[6]))
        self.assertEqual({r[6] for r in valid}, {0.0, 1.0})
        publish(self.db, valid, starts)
        self.assertNotEqual(rows, valid)
        with self.assertRaisesRegex(ValueError, "rank tolerance"):
            publish(self.db, rows, starts)
        self.assertTrue(reconcile(self.db)["matched"])
