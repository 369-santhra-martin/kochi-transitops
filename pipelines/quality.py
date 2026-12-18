"""Independent Silver checks for proposed and persisted Spark windows."""

import math
from collections import defaultdict


def validate(db, rows, starts):
    if (
        not starts
        or any(
            type(s) is not int or s % 300 or not 0 <= s < 2**63 - 300 for s in starts
        )
        or len(set(starts)) != len(starts)
    ):
        raise ValueError("Expected distinct five-minute UTC window starts")
    facts = defaultdict(list)
    for start in starts:
        for r in db.execute(
            """select f.route,f.lag,f.delay,f.passengers,v.capacity from silver f
          left join dim_vehicle v using(vehicle) where ts>=? and ts<?""",
            (start, start + 300),
        ):
            facts[start, r[0]].append(tuple(r[1:]))
    if {k[0] for k in facts} != set(starts):
        raise ValueError("Requested window has no Silver facts")
    seen = set()
    for row in rows:
        if not isinstance(row, (tuple, list)) or len(row) != 7:
            raise ValueError("Expected seven Spark columns")
        start, route, n, lag, delay, p95, load = row
        for field, value in (
            ("window start", start),
            ("count", n),
            ("telemetry lag", lag),
            ("service delay", delay),
            ("service delay P95", p95),
        ):
            if type(value) is not int or value < 0:
                raise ValueError(
                    f"Expected nonnegative integer {field} for {route} at {start}"
                )
        if type(route) is not str or not route:
            raise ValueError(f"Missing or invalid route at {start}")
        key = start, route
        if key in seen:
            raise ValueError(f"Duplicate route window {key}")
        seen.add(key)
        if key not in facts:
            raise ValueError(f"Unexpected route window {key}")
        lags, delays, passengers, capacities = zip(*facts[key])
        if (n, lag, delay) != (len(delays), sum(lags), sum(delays)):
            raise ValueError(f"Stale count, telemetry lag or service delay for {key}")
        if any(c is None or c <= 0 for c in capacities):
            raise ValueError(f"Check vehicle capacities for {key}")
        expected = sum(passengers) / sum(capacities)
        if (
            type(load) not in (float, int)
            or not 0 <= load <= 1
            or not math.isclose(load, expected, rel_tol=1e-12, abs_tol=1e-12)
        ):
            raise ValueError(f"Occupancy mismatch for {key}, expected {expected:.6f}")
        # Spark accuracy 10000 bounds rank error, not error in seconds.
        ordered = sorted(delays)
        rank = (95 * n + 99) // 100
        delta = n // 10000
        if p95 not in ordered[max(0, rank - 1 - delta) : rank + delta]:
            raise ValueError(
                f"Service delay P95 outside Silver rank tolerance for {key}"
            )
    missing = facts.keys() - seen
    if missing:
        raise ValueError(
            f"Missing {len(missing)} route windows including {min(missing)}"
        )
