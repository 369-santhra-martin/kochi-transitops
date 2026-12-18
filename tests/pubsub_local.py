"""Verify Pub/Sub → streaming DirectRunner → separate output and quarantine topics."""

import json
import os
import subprocess
import sys
import uuid

from pipelines.mobility import batch


def main():
    os.environ["PUBSUB_EMULATOR_HOST"] = "127.0.0.1:8681"
    from google.cloud import pubsub_v1

    publisher = pubsub_v1.PublisherClient()
    sub = pubsub_v1.SubscriberClient()
    project = "kochi-local"
    tag = uuid.uuid4().hex[:12]

    def channel(name):
        topic = publisher.topic_path(project, name + tag)
        subscription = sub.subscription_path(project, name + tag)
        publisher.create_topic(name=topic)
        sub.create_subscription(name=subscription, topic=topic)
        return topic, subscription

    source, windows, rejects = map(channel, ("source", "windows", "rejects"))
    process = None
    try:
        event = next(batch(3))
        raw = json.dumps(event).encode()
        for data in [raw, raw, b"invalid"]:
            publisher.publish(
                source[0], data, event_ms=str(event["event_sec"] * 1000)
            ).result(timeout=10)
        process = subprocess.Popen(
            [
                sys.executable,
                "beam_pipeline.py",
                "--runner",
                "DirectRunner",
                "--subscription",
                source[1],
                "--output",
                windows[0],
                "--dead-letter-topic",
                rejects[0],
            ]
        )

        def read(dest):
            result = sub.pull(subscription=dest[1], max_messages=1, timeout=25)
            return result.received_messages[0].message.data

        assert read(rejects) == b"invalid"
        result = json.loads(read(windows))
        assert result["events"] == 1 and result["route_id"] == event["route_id"]
        print(result)
    finally:
        if process:
            process.terminate()
            process.wait(timeout=10)
        for topic, subscription in (source, windows, rejects):
            sub.delete_subscription(subscription=subscription)
            publisher.delete_topic(topic=topic)
        publisher.stop()
        sub.close()


if __name__ == "__main__":
    main()
