"""Evidence-constrained investigation. Only vetted text can become a recommendation."""

from investigator import RULES
import re
import time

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
    tokens = lambda text: set(re.findall("[a-z]+", text.lower()))
    return sorted(
        candidates,
        key=lambda code: len(tokens(query) & tokens(" ".join([code, *BOOK[code][3:]]))),
        reverse=True,
    )


def investigate(metrics, history, logs, question, focus=None, provider=None):
    start = time.perf_counter()
    trace = []

    def tool(name, data):
        trace.append(dict(tool=name, result=data))
        return data

    signals = detect(tool("pipeline_metrics", metrics))
    tool(
        "quality_checks",
        {k: metrics[k] for k in ("duplicates", "parse_errors", "max_lag_seconds")},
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
        field, _, limit, title, severity, hypothesis, check = BOOK[code]
        unit = (
            " s"
            if field in ("delay", "max_lag_seconds")
            else "%"
            if field == "load"
            else ""
        )
        evidence = f"{metrics.get(field + '_route', 'Network')} · {field.replace('_', ' ')} = {metrics[field]}{unit} (limit {limit}{unit})"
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
            answer = f"{f['evidence']}. Operational log: {logs}. Quality checks: {trace[1]['result']}."
        elif re.search("all|summary", question, re.I):
            answer = " ".join(
                f["title"] + " — " + f["evidence"] + "." for f in findings
            )
    return dict(
        mode="offline rules" if not provider else "model assisted",
        findings=findings,
        answer=answer,
        trace=trace,
        tokens=usage,
        latency_ms=round((time.perf_counter() - start) * 1000, 3),
    )
