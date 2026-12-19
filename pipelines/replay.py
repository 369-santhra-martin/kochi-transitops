"""Generate NDJSON, replay an archive, or exercise Pub/Sub on loopback."""

import argparse
import json
import os
import time
from contextlib import closing
from itertools import batched
from pathlib import Path

from pipelines.store import append, batch, encode, open_store, recover, state


def generate(start, count, pace, seed):
    tick = start
    while not count or tick < start + count:
        for row in batch(tick, seed=seed):
            yield encode(row)
        tick += 1
        if pace:
            time.sleep(pace)


def roundtrip(db, lines):
    from google.api_core.exceptions import AlreadyExists
    from google.cloud import pubsub_v1

    os.environ["PUBSUB_EMULATOR_HOST"] = "127.0.0.1:8681"
    publisher = pubsub_v1.PublisherClient()
    sub = pubsub_v1.SubscriberClient()
    topic = publisher.topic_path("kochi-local", "telemetry")
    subscription = sub.subscription_path("kochi-local", "offline")
    try:
        publisher.create_topic(name=topic)
    except AlreadyExists:
        pass
    try:
        sub.create_subscription(name=subscription, topic=topic)
    except AlreadyExists:
        pass
    try:
        # Bound memory for long archives and paced stdin. The local consumer
        # owns this subscription and acknowledges only committed batches.
        for chunk in batched(lines, 36):
            futures = []
            for line in chunk:
                try:
                    sec = json.loads(line)["event_sec"]
                    attributes = (
                        {"event_ms": str(sec * 1000)} if type(sec) is int else {}
                    )
                except (KeyError, TypeError, ValueError):
                    attributes = {}
                futures.append(publisher.publish(topic, line.encode(), **attributes))
            for f in futures:
                f.result(timeout=15)
            remaining = len(futures)
            while remaining:
                items = sub.pull(
                    subscription=subscription, max_messages=remaining, timeout=15
                ).received_messages
                if not items:
                    raise RuntimeError("incomplete emulator delivery")
                with db:
                    append(
                        db,
                        state(db)["offset"],
                        [m.message.data.decode() for m in items],
                    )
                sub.acknowledge(
                    subscription=subscription, ack_ids=[m.ack_id for m in items]
                )
                remaining -= len(items)
    finally:
        publisher.stop()
        sub.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["generate", "replay", "emulator", "recover"])
    p.add_argument("--input", type=Path)
    p.add_argument("--db", default="replay.db")
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--seed", type=int, default=71)
    p.add_argument("--ticks", type=int, default=20)
    p.add_argument("--pace", type=float, default=0)
    a = p.parse_args()
    if a.ticks < 0 or not a.ticks and (a.command != "generate" or a.pace <= 0):
        p.error("unbounded mode needs paced generation")
    if a.command == "generate":
        for line in generate(a.start, a.ticks, a.pace, a.seed):
            print(line, flush=True)
        return
    if not a.input:
        p.error("--input required")
    with closing(open_store(a.db)) as db, a.input.open() as f, db:
        lines = (r.rstrip("\n") for r in f)
        if a.command == "emulator":
            roundtrip(db, lines)
        elif a.command == "recover":
            print(recover(db, a.offset, next(lines)))
        else:
            print(append(db, a.offset, lines))
        print(state(db))


if __name__ == "__main__":
    main()
