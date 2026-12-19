"""Loopback micro-batches. The durable outbox also survives an emulator restart."""

import argparse
import hashlib
import json
import os
import signal
import tempfile
import threading
import time
from contextlib import closing
from itertools import groupby
from pathlib import Path

from pipelines.mobility import batch, valid
from pipelines.store import (
    append,
    encode,
    expire,
    open_store,
    reconcile,
    record_tick,
    state,
)


def prepare(db, ticks):
    if not 1 <= ticks <= 240:
        raise ValueError("batch must contain 1..240 ticks")
    with db:
        db.execute("BEGIN IMMEDIATE")
        s = state(db)
        if db.execute("select mode from runtime").fetchone()[0] != "integrated":
            if s["offset"]:
                raise ValueError("use a dedicated empty integrated store")
            db.execute("update runtime set mode='integrated'")
        if not db.execute("select 1 from outbox").fetchone():
            offset = s["offset"]
            for t in range(s["tick"] + 1, s["tick"] + ticks + 1):
                for e in batch(t, s["profile"]):
                    db.execute(
                        "insert into outbox values(?,?,?,?)",
                        (offset, t, s["profile"], encode(e)),
                    )
                    offset += 1
    return [tuple(r) for r in db.execute("select * from outbox order by offset")]


def timestamp(row):
    import apache_beam as beam

    try:
        e = valid(json.loads(row[3]))
        yield beam.window.TimestampedValue((*row, True), e["event_sec"])
    except (TypeError, ValueError, KeyError, OverflowError):
        yield (*row, False)


def transform(rows):
    """Materialise the runner output, including bad rows, before committing any source offsets."""
    import apache_beam as beam
    from apache_beam.options.pipeline_options import PipelineOptions

    with tempfile.TemporaryDirectory() as folder:
        path = str(Path(folder) / "processed")
        with beam.Pipeline(
            options=PipelineOptions(["--runner=DirectRunner", "--direct_num_workers=1"])
        ) as p:
            (
                p
                | beam.Create(rows)
                | beam.FlatMap(timestamp)
                | beam.WindowInto(beam.window.FixedWindows(300))
                | beam.Map(lambda r: (r[0], r))
                | beam.CombinePerKey(min)
                | beam.Values()
                | beam.Map(json.dumps)
                | "Collect all windows" >> beam.WindowInto(beam.window.GlobalWindows())
                | beam.io.WriteToText(path, shard_name_template="")
            )
        return sorted(
            tuple(json.loads(line)) for line in Path(path).read_text().splitlines()
        )


def commit(db, processed, received, start, retention=2880):
    with db:
        db.execute("BEGIN IMMEDIATE")
        expected = [
            tuple(r) for r in db.execute("select * from outbox order by offset")
        ]
        if not expected or [r[:4] for r in processed] != expected:
            raise ValueError("partial or conflicting Beam output")
        s = state(db)
        if s["offset"] != expected[0][0]:
            raise ValueError("stale writer")
        for tick, group in groupby(processed, key=lambda x: x[1]):
            part = list(group)
            if tick != state(db)["tick"] + 1:
                raise ValueError("out-of-order tick")
            t = time.perf_counter()
            lines = [r[3] for r in part]
            counts = append(db, part[0][0], lines)
            if counts["rejected"] != sum(not r[4] for r in part):
                raise ValueError("schema mismatch")
            record_tick(db, tick, part[0][2], lines, counts, t)
        db.execute(
            "insert into runs values(?,?,?,?,?,?,?)",
            (
                s["offset"],
                expected[-1][0],
                tick,
                received,
                sum(r[4] for r in processed),
                sum(not r[4] for r in processed),
                round((time.perf_counter() - start) * 1000),
            ),
        )
        db.execute("update checkpoint set profile=?", (s["profile"],))
        db.execute("delete from outbox")
        expire(db, retention)
        result = reconcile(db)
        if not result["matched"]:
            raise ValueError("failed reconciliation")
    return result


def cycle(db, path, ticks, retention=2880):
    os.environ["PUBSUB_EMULATOR_HOST"] = "127.0.0.1:8681"
    from google.api_core.exceptions import AlreadyExists
    from google.cloud import pubsub_v1

    start = time.perf_counter()
    rows = prepare(db, ticks)
    tag = (
        "mobility-"
        + hashlib.sha256(str(Path(path).resolve()).encode()).hexdigest()[:16]
    )
    pub = pubsub_v1.PublisherClient()
    sub = pubsub_v1.SubscriberClient()
    topic = pub.topic_path("kochi-local", tag)
    name = sub.subscription_path("kochi-local", tag)
    try:
        try:
            pub.create_topic(name=topic)
        except AlreadyExists:
            pass
        try:
            sub.create_subscription(name=name, topic=topic, ack_deadline_seconds=180)
        except AlreadyExists:
            pass
        futures = [pub.publish(topic, encode(r).encode()) for r in rows]
        for f in futures:
            f.result(timeout=30)
        messages = []
        seen = set()
        acks = []
        until = time.monotonic() + 90
        while len(seen) < len(rows):
            if time.monotonic() > until:
                raise TimeoutError("missing deliveries")
            pulled = sub.pull(subscription=name, max_messages=500, timeout=20)
            for item in pulled.received_messages:
                row = tuple(json.loads(item.message.data))
                if row[0] < rows[0][0]:
                    # A previously committed delivery may outlive its acknowledgement.
                    from pipelines.store import digest

                    prior = db.execute(
                        "select raw from bronze where offset=?", (row[0],)
                    ).fetchone()
                    if not prior or prior[0] not in (row[3], digest(row[3])):
                        raise ValueError("stale delivery conflict")
                else:
                    if row[0] > rows[-1][0] or rows[row[0] - rows[0][0]] != row:
                        raise ValueError("delivery conflict")
                    seen.add(row[0])
                    messages.append(row)
                acks.append(item.ack_id)
            if len(acks) > 4 * len(rows) + 10000:
                raise ValueError("excess deliveries")
        result = commit(db, transform(messages), len(messages), start, retention)
        for i in range(0, len(acks), 200):
            sub.acknowledge(subscription=name, ack_ids=acks[i : i + 200])
        return result
    finally:
        pub.stop()
        sub.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", required=True)
    p.add_argument("--ticks", type=int, default=120)
    p.add_argument("--follow", action="store_true")
    a = p.parse_args()
    retention = int(os.getenv("TRANSIT_RETENTION_TICKS", "2880"))
    if not 120 <= retention <= 172800:
        p.error("retention must be 120..172800 ticks")
    stop = threading.Event()
    if a.follow:
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: stop.set())
    with closing(open_store(a.db)) as db:
        try:
            while not stop.is_set():
                if a.follow:
                    with db:
                        db.execute(
                            "insert or replace into heartbeat values(1,unixepoch())"
                        )
                s = state(db)
                # Always finish an interrupted batch, even if a pause was queued.
                if (
                    not a.follow
                    or s["speed"]
                    or db.execute("select 1 from outbox limit 1").fetchone()
                ):
                    n = a.ticks if s["tick"] < 0 or not a.follow else s["speed"] or 1
                    print(json.dumps(cycle(db, a.db, n, retention)), flush=True)
                if not a.follow:
                    break
                stop.wait(1)
        finally:
            if a.follow:
                with db:
                    db.execute("delete from heartbeat where id=1")


if __name__ == "__main__":
    main()
