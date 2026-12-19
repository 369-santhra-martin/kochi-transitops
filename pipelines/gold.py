"""Incremental historical publication. No database locks during Spark execution."""

import argparse
from contextlib import closing

from pipelines.quality import validate
from pipelines.store import open_store, reconcile


def publish(db, rows, starts):
    try:
        return _publish(db, list(rows or ()), list(starts or ()))
    except ValueError as exc:
        with db:
            db.execute(
                "insert or replace into publication_error values(1,?)", (str(exc),)
            )
        raise


def _publish(db, rows, starts):
    with db:
        db.execute("BEGIN IMMEDIATE")
        validate(db, rows, starts)
        db.execute(
            "create temp table if not exists selected(start integer primary key)"
        )
        db.execute("delete from selected")
        db.executemany("insert into selected values(?)", [(s,) for s in starts])
        expected = sorted(
            tuple(r)
            for r in db.execute(
                "select start,route,events,lag_sum,delay_sum from gold join selected using(start)"
            )
        )
        if not expected or expected != sorted(tuple(r[:5]) for r in rows):
            raise ValueError("stale or incomplete Spark result")
        db.execute("delete from spark_gold where start in (select start from selected)")
        db.executemany("insert into spark_gold values(?,?,?,?,?,?,?)", rows)
        db.execute("delete from changes where start in (select start from selected)")
        db.execute("delete from publication_error")
        if not reconcile(db)["matched"]:
            raise ValueError("Gold reconciliation failed")
    return len(rows)


def refresh(path, limit=288, start=None, end=None):
    if not 1 <= limit <= 288:
        raise ValueError("max 288 windows per job")
    with closing(open_store(path)) as db:
        with db:
            db.execute("BEGIN")
            starts = [
                r[0]
                for r in db.execute(
                    "select start from changes order by start limit ?", (limit,)
                )
            ]
            if start is not None:
                if end is None or not start < end <= start + 86400:
                    raise ValueError("supply a bounded UTC epoch interval")
                starts = [
                    r[0]
                    for r in db.execute(
                        "select distinct start from gold where start>=? and start<? order by start limit ?",
                        (start, end, limit),
                    )
                ]
            if not starts:
                return 0
            db.execute("create temp table targets(start integer primary key)")
            db.executemany("insert into targets values(?)", [(s,) for s in starts])
            data = [
                tuple(r)
                for r in db.execute("""select t.start,f.route,f.lag,f.delay,f.passengers,v.capacity
                from targets t join silver f on f.ts>=t.start and f.ts<t.start+300 join dim_vehicle v using(vehicle)""")
            ]
        from pyspark.sql import SparkSession

        spark = (
            SparkSession.builder.appName("KochiGold")
            .config("spark.ui.enabled", "false")
            .getOrCreate()
        )
        try:
            spark.createDataFrame(
                data, ["start", "route", "lag", "delay", "passengers", "capacity"]
            ).createOrReplaceTempView("movement")
            rows = spark.sql("""SELECT start,route,count(*),sum(lag),sum(delay),
                  percentile_approx(delay,0.95,10000),sum(passengers)/sum(capacity)
                  FROM movement GROUP BY start,route""").collect()
        finally:
            spark.stop()
        return publish(db, rows, starts)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--db", required=True)
    p.add_argument("--start", type=int)
    p.add_argument("--end", type=int)
    p.add_argument("--limit", type=int, default=288)
    print(
        "Published route windows",
        refresh(
            **{"path" if k == "db" else k: v for k, v in vars(p.parse_args()).items()}
        ),
    )
