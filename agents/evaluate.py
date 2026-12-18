"""Held-out combinations and boundary cases, separate from the movement generator."""

import statistics

from agents.investigation import investigate
from synthetic import findings


def cases():
    # Analyst-authored expected classes. No profile or label is sent to a provider.
    for lag, delay, load, errors, dupes, heartbeat, expected in [
        (120, 300, 92, 0, 0, True, []),
        (121, 90, 75, 0, 0, True, ["freshness_breach"]),
        (42, 301, 60, 0, 0, True, ["service_delay"]),
        (6, 150, 93, 0, 0, True, ["crowding"]),
        (60, 95, 90, 4, 1, True, ["schema_or_parse_failure", "duplicate_events"]),
        (0, 0, 0, 0, 0, False, ["source_unavailable"]),
        (
            155,
            320,
            60,
            2,
            0,
            True,
            ["service_delay", "freshness_breach", "schema_or_parse_failure"],
        ),
        (88, 400, 96, 0, 3, True, ["service_delay", "crowding", "duplicate_events"]),
        (
            300,
            300,
            92,
            0,
            2,
            False,
            ["source_unavailable", "duplicate_events", "freshness_breach"],
        ),
        (5, 18, 53, 0, 0, True, []),
    ]:
        yield (
            dict(
                max_lag_seconds=lag,
                delay=delay,
                load=load,
                parse_errors=errors,
                duplicates=dupes,
                source_heartbeat=heartbeat,
            ),
            sorted(expected),
        )


def evaluate(provider=None):
    import time

    baseline = []
    pipeline = []
    durations = []
    reference = []
    tokens = []
    rejected = 0
    for metrics, expected in cases():
        start = time.perf_counter()
        baseline.append(findings(metrics, metrics["source_heartbeat"]) == expected)
        reference.append((time.perf_counter() - start) * 1000)
        try:
            report = investigate(
                metrics, [], [], "Summarise all observed signals", provider=provider
            )
        except ValueError:
            rejected += 1
            pipeline.append(False)
            continue
        pipeline.append(sorted(f["code"] for f in report["findings"]) == expected)
        durations.append(report["latency_ms"])
        tokens.append(report["tokens"])
    return dict(
        cases=len(pipeline),
        baseline=sum(baseline),
        matches=sum(pipeline),
        rejected=rejected,
        median_ms=round(statistics.median(durations), 4) if durations else None,
        baseline_ms=round(statistics.median(reference), 5),
        tokens=sum(tokens) if tokens and None not in tokens and not rejected else None,
        provider="ADK" if provider else "Offline rules",
    )


if __name__ == "__main__":
    import sys

    from agents.provider import gemini

    print(evaluate(gemini if "--live" in sys.argv else None))
