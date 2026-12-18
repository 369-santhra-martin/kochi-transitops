"""Optional PySpark batch replay; local or Dataproc submission. Reads legacy events and enriched mobility records."""

import argparse

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql.types import LongType, StringType, StructField, StructType


def main():
    p = argparse.ArgumentParser()
    p.add_argument("input")
    p.add_argument("output")
    a = p.parse_args()
    spark = SparkSession.builder.appName("TransitOpsSyntheticBatch").getOrCreate()
    schema = StructType(
        [
            StructField(k, StringType())
            for k in ("lon", "lat", "event_id", "route_id", "provenance")
        ]
        + [
            StructField(k, LongType())
            for k in ("event_sec", "ingest_sec", "passengers", "capacity", "delay")
        ]
    )
    raw = spark.read.schema(schema).json(a.input)
    valid = raw.filter(
        (
            F.col("passengers").isNull()
            | (
                F.col("lon").cast("double").between(-180, 180)
                & F.col("lat").cast("double").between(-90, 90)
                & (F.col("capacity") > 0)
                & (F.col("delay") >= 0)
                & F.col("passengers").between(0, F.col("capacity"))
            )
        )
        & F.col("event_id").isNotNull()
        & F.col("route_id").isNotNull()
        & (F.col("provenance") == "synthetic")
        & (F.col("event_sec") >= 0)
        & (F.col("ingest_sec") >= F.col("event_sec"))
    )
    dedup = (
        valid.withColumn(
            "rn",
            F.row_number().over(
                Window.partitionBy("event_id").orderBy(
                    "ingest_sec", "route_id", "event_sec"
                )
            ),
        )
        .filter("rn=1")
        .drop("rn")
    )
    (
        dedup.groupBy("route_id")
        .agg(
            F.count("*").alias("events"),
            F.avg(F.col("ingest_sec") - F.col("event_sec")).alias("avg_lag_s"),
            F.avg("delay").alias("avg_delay_s"),
            (
                F.sum("passengers")
                / F.sum(F.when(F.col("passengers").isNotNull(), F.col("capacity")))
            ).alias("mean_occupancy"),
            F.expr("percentile_approx(delay,0.95)").alias("p95_delay"),
        )
        .write.mode("errorifexists")
        .parquet(a.output)
    )
    spark.stop()


if __name__ == "__main__":
    main()
