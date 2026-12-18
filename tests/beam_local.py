"""Finite streaming test with an on-time firing, late update and expired input."""

import json

import apache_beam as beam
from apache_beam.options.pipeline_options import PipelineOptions
from apache_beam.testing.test_stream import TestStream
from apache_beam.testing.util import assert_that, equal_to

from beam_pipeline import transform
from pipelines.mobility import batch


def line(i):
    return json.dumps(dict(next(batch(i)), event_sec=30 * i, ingest_sec=30 * i + 2))


with beam.Pipeline(
    options=PipelineOptions(["--streaming", "--runner=DirectRunner"])
) as p:
    rows = p | (
        TestStream()
        .advance_watermark_to(0)
        .add_elements([line(1), line(1), "invalid"])
        .advance_watermark_to(301)
        .add_elements([line(2)])
        .advance_watermark_to(450)
        .add_elements([line(3)])
        .advance_watermark_to_infinity()
    )
    totals, dlq = transform(rows)
    assert_that(
        totals | beam.Map(lambda raw: json.loads(raw)["events"]), equal_to([1, 2])
    )
    assert_that(dlq, equal_to(["invalid"]), label="check rejects")
