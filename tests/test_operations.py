import unittest

from agents.evaluate import evaluate
from agents.investigation import investigate
from pipelines.store import (
    advance,
    append,
    batch,
    encode,
    open_store,
    recover,
    repair_positions,
    state,
)


class Operations(unittest.TestCase):
    def setUp(self):
        self.db = open_store()
        self.addCleanup(self.db.close)

    def test_atomic(self):
        d = self.db
        a = encode(next(batch(100)))
        with d:
            append(d, 0, [a])
        with d:
            self.assertEqual(append(d, 0, [a, a])["duplicate"], 1)
        with self.assertRaises(ValueError), d:
            append(d, 0, ["different"])
        with self.assertRaises(ValueError), d:
            append(d, 3, [a])
        with self.assertRaises(RuntimeError), d:
            append(d, 2, ["bad"])
            raise RuntimeError()
        self.assertEqual(state(d)["offset"], 2)

    def test_late(self):
        d = self.db
        old = encode(next(batch(1)))
        with d:
            self.assertEqual(append(d, 0, [encode(next(batch(100))), old])["late"], 1)
            self.assertEqual(recover(d, 1, old), "accepted")
        with self.assertRaises(ValueError), d:
            recover(d, 1, old)
        self.assertEqual(d.execute("select sum(events) from gold").fetchone()[0], 2)

    def test_recover(self):
        advance(self.db, "schema")
        self.assertEqual([repair_positions(self.db), repair_positions(self.db)], [1, 0])
        self.assertEqual(
            self.db.execute("select count(*) from silver").fetchone()[0], 36
        )

    def test_seed(self):
        self.assertEqual(list(batch(7)), list(batch(7)))
        self.assertNotEqual(list(batch(8)), list(batch(7)))

    def test_output(self):
        m = advance(self.db, "lag")
        with self.assertRaises(ValueError):
            investigate(
                m,
                [],
                [],
                "why",
                provider=lambda *_: (
                    {"priority": "invented", "categories": ["invented"]},
                    7,
                    [],
                ),
            )
        self.assertEqual(
            investigate(
                m,
                [],
                [],
                "why",
                provider=lambda *_: (
                    {
                        "priority": "freshness_breach",
                        "categories": ["freshness_breach"],
                    },
                    7,
                    [],
                ),
            )["tokens"],
            7,
        )

    def test_cases(self):
        self.assertEqual(evaluate()["matches"], 10)

    def test_corrupt_and_conflicting_recovery(self):
        d = self.db
        x = next(batch(1))
        with d:
            bad = [
                dict(x, lon=False),
                dict(x, capacity=0),
                dict(x, delay=2**80),
                dict(x, vehicle_id="bogus"),
            ]
            self.assertEqual(append(d, 0, map(encode, bad))["rejected"], 4)
        with self.assertRaises(ValueError), d:
            recover(d, 1, encode(next(batch(2))))

    def test_late_duplicate(self):
        d = self.db
        old = encode(next(batch(1)))
        with d:
            c = append(d, 0, [old, encode(next(batch(50))), old])
        self.assertEqual((c["accepted"], c["duplicate"], c["late"]), (2, 1, 0))
