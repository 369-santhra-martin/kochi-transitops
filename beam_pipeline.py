"""Bounded text or streaming Pub/Sub. Each pane is a cumulative upsert per corridor/window."""

import argparse
import json

import apache_beam as beam
from apache_beam.options.pipeline_options import PipelineOptions
from apache_beam.transforms.window import FixedWindows


class Parse(beam.DoFn):
    def process(self, line):
        try:
            x = json.loads(line)
            if not isinstance(x, dict) or any(
                not isinstance(x.get(k), str) or not x[k]
                for k in ("event_id", "route_id")
            ):
                raise ValueError("id")
            t, a = x["event_sec"], x["ingest_sec"]
            if (
                type(t) is not int
                or type(a) is not int
                or not 0 <= t <= a
                or x.get("provenance") != "synthetic"
            ):
                raise ValueError("timestamp or provenance")
            if "passengers" in x:
                from pipelines.mobility import valid

                valid(x)
            yield beam.window.TimestampedValue((x["event_id"], x), t)
        except (ValueError, KeyError, TypeError):
            yield beam.pvalue.TaggedOutput("rejects", line)


class FormatCount(beam.DoFn):
    def process(
        self, value, window=beam.DoFn.WindowParam, pane=beam.DoFn.PaneInfoParam
    ):
        yield json.dumps(
            {
                "pane": pane.index,
                "route_id": value[0],
                "events": value[1],
                "window_start_sec": float(window.start),
                "window_end_sec": float(window.end),
            }
        )


def decode(data):
    return data.decode("utf-8", errors="replace")


def to_bytes(line):
    return line.encode()


def transform(lines, early_count=None):
    from apache_beam.transforms import trigger

    parsed = lines | beam.ParDo(Parse()).with_outputs("rejects", main="valid")
    # Repeated late firings must not double-count previously emitted IDs.
    totals = (
        parsed.valid
        | beam.WindowInto(
            FixedWindows(300),
            trigger=trigger.AfterWatermark(
                early=trigger.AfterCount(early_count) if early_count else None,
                late=trigger.AfterCount(1),
            ),
            allowed_lateness=120,
            accumulation_mode=trigger.AccumulationMode.ACCUMULATING,
        )
        | "Route and ID" >> beam.Map(lambda pair: (pair[1]["route_id"], pair[0]))
        | "Unique per route" >> beam.CombinePerKey(beam.combiners.ToSetCombineFn())
        | beam.MapTuple(lambda k, ids: (k, len(ids)))
        | beam.ParDo(FormatCount())
    )
    return totals, parsed.rejects


def main():
    p = argparse.ArgumentParser()
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--input")
    source.add_argument("--subscription")
    p.add_argument("--output", required=True)
    p.add_argument("--dead-letter-topic")
    a, opts = p.parse_known_args()
    if a.subscription:
        if not a.dead_letter_topic:
            p.error("streaming requires --dead-letter-topic")
        opts.extend(["--streaming", "--save_main_session"])
    with beam.Pipeline(options=PipelineOptions(opts)) as pipeline:
        if a.subscription:
            lines = (
                pipeline
                | beam.io.ReadFromPubSub(
                    subscription=a.subscription, timestamp_attribute="event_ms"
                )
                | beam.Map(decode)
            )
        else:
            lines = pipeline | beam.io.ReadFromText(a.input)
        totals, rejects = transform(lines, early_count=2 if a.subscription else None)
        for rows, name, topic in [
            (totals, "counts", a.output),
            (rejects, "rejects", a.dead_letter_topic),
        ]:
            if a.subscription:
                (
                    rows
                    | name + " bytes" >> beam.Map(to_bytes)
                    | name >> beam.io.WriteToPubSub(topic)
                )
            else:
                rows | name >> beam.io.WriteToText(a.output + "/" + name)


if __name__ == "__main__":
    main()
