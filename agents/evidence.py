"""Bounded, observation-first inference. Untrusted free text never becomes an instruction or action."""

import math
import re
import statistics


def number(v):
    return type(v) in (int, float) and abs(v) < 1e15 and math.isfinite(v)


def samples_for(db, ts):
    # Capture the extreme records deterministically, not just the first few vehicles.
    return [
        dict(r)
        for r in db.execute(
            """with ranked as (
        select event_id,route,vehicle,lag,delay,passengers,capacity,
        row_number() over(order by lag desc,event_id) a,
        row_number() over(order by delay desc,event_id) b,
        row_number() over(order by 1.0*passengers/capacity desc,event_id) c
        from silver join dim_vehicle using(vehicle,route) where ts=?)
        select event_id,route,vehicle,lag,delay,passengers,capacity from ranked where min(a,b,c)<=2 limit 6""",
            (ts,),
        )
    ]


def anomalies(now, baseline):
    """Robust, field-independent shift test against only preceding observations."""
    result = []
    for field, v in list(now.items())[:32]:
        if not re.fullmatch("[a-z_]{1,40}", field) or field == "tick" or not number(v):
            continue
        series = [p[field] for p in baseline[-60:] if number(p.get(field))]
        if len(series) < 8:
            continue
        middle = statistics.median(series)
        mad = statistics.median(abs(x - middle) for x in series)
        if abs(v - middle) > max(6 * 1.4826 * mad, abs(middle) * 0.5, 2):
            result.append(dict(field=field, value=v, median=middle, n=len(series)))
    return result[:6]


def analyse(metrics, baseline, samples, logs):
    shifts = anomalies(metrics, baseline)
    required = ("max_lag_seconds", "delay", "load", "parse_errors", "duplicates")
    missing = [k for k in required if not number(metrics.get(k)) or metrics[k] < 0]
    if type(metrics.get("source_heartbeat")) is not bool:
        missing.append("source_heartbeat")
    evidence = {}
    hypotheses = []
    conflicts = []
    against = {}

    def observe(id_, text):
        evidence[id_] = text

    def propose(code, label, ids, check):
        hypotheses.append(dict(id=code, label=label, refs=ids, check=check))

    for item in shifts:
        key = "shift_" + item["field"]
        observe(
            key,
            f"{item['field'].replace('_', ' ')} is {item['value']} vs a previous median of {item['median']} across {item['n']} observations.",
        )
    if not missing:
        lag = metrics["max_lag_seconds"]
        delay = metrics["delay"]
        if not metrics["source_heartbeat"]:
            observe("heartbeat", "Source heartbeat missing.")
            if samples or metrics.get("vehicles", 0) > 0:
                against["heartbeat"] = "Movement records are still arriving."
                conflicts.append("Events arrived despite a missing heartbeat.")
            propose(
                "source",
                "Producer or heartbeat reporting interruption",
                ["heartbeat"],
                "Compare producer health with broker arrivals.",
            )
        for field, value, limit in [
            ("lag", lag, 120),
            ("delay", delay, 300),
            ("load", metrics["load"], 92),
        ]:
            values = [
                s.get(field)
                if field != "load"
                else round(s["passengers"] * 100 / s["capacity"])
                for s in samples
                if field in s
                or field == "load"
                and s.get("capacity")
                and "passengers" in s
            ]
            actual = max((v for v in values if number(v)), default=None)
            if actual is not None and actual != value:
                against[field] = (
                    f"Silver maximum {actual} contradicts reported {field} of {value}."
                )
                conflicts.append(f"{field} disagrees with the event sample maximum.")
            if value <= limit:
                continue
            observe(field, f"{field} peaked at {value} (threshold {limit}).")
            if actual == value:
                observe(
                    "sample_" + field, f"Silver sample confirms {field} of {actual}."
                )
        durations = [r["runtime"] for r in logs if number(r.get("runtime"))]
        if lag > 120:
            if durations and durations[0] > max(100, statistics.median(durations) * 4):
                observe("runtime", f"Batch processing rose to {durations[0]} ms.")
                propose(
                    "processing",
                    "Local processing pressure coincides with late telemetry",
                    ["lag", "runtime"],
                    "Compare queue depth with worker saturation.",
                )
            propose(
                "ingestion",
                "Delay before or during ingestion",
                ["lag"] + (["sample_lag"] if "sample_lag" in evidence else []),
                "Check message publish and receive times before attributing a broker fault.",
            )
        if delay > 300:
            propose(
                "service",
                "Service disruption or longer dwell time",
                ["delay"] + (["sample_delay"] if "sample_delay" in evidence else []),
                "Compare stop arrivals with dispatch records.",
            )
        if metrics["load"] > 92:
            propose(
                "demand",
                "Capacity pressure",
                ["load"] + (["sample_load"] if "sample_load" in evidence else []),
                "Compare boarding counts at consecutive stops.",
            )
        for field, label, check in [
            (
                "duplicates",
                "Redelivery or publisher retry",
                "Inspect delivery attempts and identifiers.",
            ),
            (
                "parse_errors",
                "Payload contract mismatch",
                "Review the original quarantined payload.",
            ),
        ]:
            if metrics[field] > 0:
                observe(field, f"{metrics[field]} {field.replace('_', ' ')} observed.")
                propose(field, label, [field], check)
    # The sampled maxima come from the same feed. They support the observed
    # symptom, but cannot establish the upstream cause.
    limitations = {
        "ingestion": "No broker delivery timestamps are available to isolate the delay.",
        "processing": "A local runtime spike can coincide with unrelated source delays.",
        "service": "No dispatch or dwell-time record separates congestion from longer stops.",
        "demand": "A peak load alone cannot distinguish demand from reduced frequency.",
        "duplicates": "Producer retries and broker redelivery share the same identifier.",
        "parse_errors": "The rejected field alone does not identify a faulty producer.",
        "source": "A lost heartbeat could reflect an independent monitoring failure.",
    }
    for h in hypotheses:
        h["counter"] = [against[k] for k in h["refs"] if k in against]
        h["confidence"] = (
            "Disputed" if h["counter"] else "Moderate" if len(h["refs"]) > 1 else "Low"
        )
        h["uncertainty"] = limitations[h["id"]]
    hypotheses.sort(key=lambda h: -len(h["refs"]))
    reason = None
    if missing:
        reason = "Missing or invalid measurements: " + ", ".join(missing)
    elif conflicts:
        reason = " ".join(conflicts)
    elif shifts and not hypotheses:
        reason = (
            "Unclassified change. Inspect independent samples before assigning a cause."
        )
    elif hypotheses and (
        len(hypotheses[0]["refs"]) < 2
        or len(hypotheses) > 1
        and len(hypotheses[0]["refs"]) == len(hypotheses[1]["refs"])
    ):
        reason = (
            "Only one signal supports this explanation."
            if len(hypotheses) == 1
            else "Several explanations remain plausible."
        )
    verified = [k for k in evidence if k.startswith("sample_")] if not conflicts else []
    return dict(
        observations=evidence,
        hypotheses=hypotheses,
        verified=verified,
        conflicts=conflicts,
        shifts=shifts,
        abstain=bool(reason),
        reason=reason,
        missing=missing,
        recommendation="Reconcile the conflicting or incomplete evidence first."
        if reason
        else hypotheses[0]["check"]
        if hypotheses
        else "Continue monitoring.",
        root_cause=None,
    )


def verify(review, choice):
    """A model may choose a supported comparison, never assert a confirmed cause."""
    if not isinstance(choice, dict) or set(choice) != {
        "hypothesis",
        "references",
        "abstain",
    }:
        raise ValueError("unsupported claim")
    if (
        choice["abstain"] is True
        and choice["hypothesis"] is None
        and choice["references"] == []
    ):
        review.update(
            abstain=True,
            reason=review["reason"] or "Provider declined attribution.",
            recommendation="Collect independent evidence.",
        )
        return
    if review["abstain"] or choice["abstain"] is not False:
        raise ValueError("unwarranted attribution")
    candidate = next(
        (h for h in review["hypotheses"] if h["id"] == choice["hypothesis"]), None
    )
    refs = choice["references"]
    if (
        not candidate
        or not isinstance(refs, list)
        or not all(isinstance(k, str) for k in refs)
        or sorted(refs) != sorted(candidate["refs"])
        or len(refs) < 2
    ):
        raise ValueError("unsupported evidence")
    review["selection"] = candidate["id"]
    review["recommendation"] = candidate["check"]
