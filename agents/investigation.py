"""Evidence-constrained investigation. Only vetted text can become a recommendation."""

import re
import time

from agents.evidence import analyse, verify
from investigator import RULES

# signal, comparison, threshold, title, severity, hypothesis, check
BOOK = {
    "source_unavailable": (
        "source_heartbeat",
        False,
        0,
        "Source heartbeat lost",
        "High",
        "The producer may have stopped.",
        RULES[0][2],
    ),
    "schema_or_parse_failure": (
        "parse_errors",
        True,
        0,
        "Invalid position data",
        "Medium",
        "A missing field may be breaking validation.",
        RULES[1][2],
    ),
    "duplicate_events": (
        "duplicates",
        True,
        0,
        "Repeated messages",
        "Low",
        "A publisher may be retrying after a lost acknowledgement.",
        RULES[2][2],
    ),
    "freshness_breach": (
        "max_lag_seconds",
        True,
        120,
        "Telemetry lag",
        "High",
        "Messages may be waiting in a broker backlog.",
        RULES[3][2],
    ),
    "service_delay": (
        "delay",
        True,
        300,
        "Service delay",
        "High",
        "Congestion or longer dwell times could explain the delay.",
        "Compare arrival gaps with the previous trip before changing dispatch.",
    ),
    "crowding": (
        "load",
        True,
        92,
        "High occupancy",
        "Medium",
        "Boarding demand may exceed current frequency.",
        "Check loads at adjacent stations before requesting another train.",
    ),
}


def detect(m):
    return [
        k
        for k, (field, positive, limit, *_) in BOOK.items()
        if (m[field] > limit) == positive
    ]


def retrieve(query, candidates):
    def tokens(text):
        return set(re.findall("[a-z]+", text.lower())) - {
            "a",
            "the",
            "and",
            "or",
            "in",
            "to",
            "on",
            "is",
            "of",
            "this",
            "may",
        }

    return sorted(
        candidates,
        key=lambda code: len(tokens(query) & tokens(" ".join([code, *BOOK[code][3:]]))),
        reverse=True,
    )


def investigate(
    metrics,
    history,
    logs,
    question,
    focus=None,
    provider=None,
    *,
    samples=None,
    baseline=None,
):
    start = time.perf_counter()
    trace = []

    def tool(name, data):
        trace.append(dict(tool=name, result=data))
        return data

    samples = (samples or [])[:6]
    history = history[:30]
    logs = logs[:8]
    review = analyse(metrics, baseline or [], samples, logs)
    tool("pipeline_metrics", metrics)
    signals = [] if review["missing"] else detect(metrics)
    tool("event_samples", samples)
    tool("hypothesis_comparison", review.copy())
    tool(
        "quality_checks",
        {k: metrics.get(k) for k in ("duplicates", "parse_errors", "max_lag_seconds")},
    )
    previous = tool("incident_history", history)
    tool("operational_log", logs)
    ranked = retrieve(question, signals)
    if focus in ranked:
        ranked.insert(0, ranked.pop(ranked.index(focus)))
    docs = tool("runbook_search", {k: BOOK[k][3:] for k in ranked})
    usage = None
    if provider:
        decision, usage, events = provider(question, trace)
        if isinstance(decision, dict) and "comparison" in decision:
            decision = decision.copy()
            verify(review, decision.pop("comparison"))
        if not isinstance(decision, dict) or set(decision) != {
            "categories",
            "priority",
        }:
            raise ValueError("invalid decision")
        selected = decision["categories"]
        if (
            not isinstance(selected, list)
            or not all(isinstance(x, str) for x in selected)
            or sorted(selected) != sorted(signals)
            or decision["priority"] not in (signals or [None])
        ):
            raise ValueError("unsupported or missing evidence")
        ranked = retrieve(question, selected)
        if ranked:
            ranked.insert(0, ranked.pop(ranked.index(decision["priority"])))
        trace.extend(events)
    findings = []
    for code in ranked:
        field, _, limit = BOOK[code][:3]
        title, severity, hypothesis, check = docs[code]
        unit = (
            " s"
            if field in ("delay", "max_lag_seconds")
            else "%"
            if field == "load"
            else ""
        )
        label = {
            "max_lag_seconds": "peak ingest lag",
            "delay": "service delay",
            "load": "occupancy",
            "parse_errors": "rejected rows",
            "duplicates": "repeated events",
        }.get(field, field)
        evidence = f"{metrics.get(field + '_route', 'Network')} · {label} reached {metrics[field]}{unit} against a limit of {limit}{unit}"
        if field == "source_heartbeat":
            evidence = "The source heartbeat is missing"
        count = sum(h["code"] == code for h in previous)
        findings.append(
            dict(
                code=code,
                title=title,
                severity=severity,
                evidence=evidence,
                hypothesis=hypothesis,
                check=check,
                prior=count,
                citations=["pipeline_metrics", "incident_history", "runbook_search"],
            )
        )
    answer = "No thresholds were breached at this checkpoint."
    if findings:
        f = findings[0]
        answer = f"{f['title']}. {f['evidence']}. Possible cause: {f['hypothesis']} {f['check']}"
        if re.search(r"history|often|previous|before|recurr", question, re.I):
            answer = f"{f['title']} appeared {f['prior']} times in the preceding {len(previous)} incidents. {f['evidence']}."
        elif re.search(r"fix|resolve|action|next|recommend", question, re.I):
            answer = f"{f['check']} Evidence: {f['evidence']}. No corrective action has been applied."
        elif re.search(r"log|evidence|quality", question, re.I):
            times = [l["runtime"] for l in logs if "runtime" in l]
            timing = (
                f" Recent batches took {min(times):.1f}–{max(times):.1f} ms."
                if times
                else ""
            )
            answer = f"{f['evidence']}.{timing} The batch contained {metrics['parse_errors']} invalid and {metrics['duplicates']} duplicate messages."
        elif re.search("all|summary", question, re.I):
            answer = " ".join(
                f["title"] + " — " + f["evidence"] + "." for f in findings
            )
    if review["missing"] or review["conflicts"]:
        answer = "I cannot verify a diagnosis. " + review["reason"]
    elif review["shifts"] and not findings:
        answer = " ".join(review["observations"].values()) + " " + review["reason"]
    if re.search(r"compare|root cause|certain|confidence", question, re.I):
        answer = review["reason"] or "No root cause is proven."
        answer += " " + review["recommendation"]
    return dict(
        review=review,
        mode="offline rules" if not provider else "model assisted",
        findings=findings,
        answer=answer,
        trace=trace,
        tokens=usage,
        latency_ms=round((time.perf_counter() - start) * 1000, 3),
    )
