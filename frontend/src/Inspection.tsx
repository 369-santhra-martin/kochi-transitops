import { useState } from "react";
import {
  Radio,
  Layers3,
  HardDrive,
  Database,
  GitMerge,
  CheckCircle2,
  ChevronRight,
  ScanSearch,
} from "lucide-react";
import { Data, Report, fmt, timestamp } from "./types";

export function Architecture({ d }: { d: Data }) {
  const [selected, choose] = useState(0);
  const b = d.balance,
    run = d.run;
  const nodes = [
    {
      label: run ? "Pub/Sub" : "Simulator",
      icon: Radio,
      n: run ? run.received : b.bronze,
      unit: run ? "last delivery batch" : "emitted messages",
      info: run
        ? "Local emulator deliveries before Beam offset deduplication."
        : "Seeded Metro, Water Metro and bus events enter the local store directly.",
    },
    ...(run
      ? [
          {
            label: "Beam",
            icon: GitMerge,
            n: run.beam_ok,
            unit: "valid in batch",
            info:
              "Source offsets " +
              run.first_offset +
              "–" +
              run.last_offset +
              " · " +
              run.rejects +
              " schema rejects · " +
              fmt(run.elapsed_ms) +
              " ms end to end.",
          },
        ]
      : []),
    {
      label: "Bronze",
      icon: HardDrive,
      n: b.bronze,
      unit: "source positions",
      info:
        fmt(d.counts.duplicate || 0) +
        " repeat deliveries · " +
        fmt(b.pending) +
        " outstanding dead letters. Original classifications survive recovery.",
    },
    {
      label: "Silver",
      icon: Database,
      n: b.silver,
      unit: "unique movements",
      info: "One validated fact per event ID. Late input beyond the two-minute watermark goes to quarantine.",
    },
    {
      label: d.spark_windows ? "Spark + SQL" : "SQL Gold",
      icon: Layers3,
      n: b.gold,
      unit: "events in windows",
      info:
        fmt(d.spark_windows) +
        " route windows have verified Spark enrichments. New or corrected windows use SQL until the next refresh.",
    },
    {
      label: "Serving",
      icon: ScanSearch,
      n: d.vehicles.length,
      unit: "vehicles now",
      info:
        "FastAPI reads a consistent checkpoint. Charts span " +
        fmt(d.series.length / 2) +
        " simulated minutes.",
    },
  ];
  const node = nodes[selected] || nodes[0];
  return (
    <section className="panel architecture">
      <header>
        <h2>Processing path</h2>
        <small
          className={
            b.matched && !b.last_failure ? "ok quality" : "warn quality"
          }
        >
          {!b.matched
            ? "Check failed"
            : b.last_failure
              ? "Refresh rejected"
              : "● Reconciled"}
        </small>
      </header>
      <div className="nodes">
        {nodes.map(({ label, icon: Icon, n, unit }, i) => (
          <button
            key={label}
            aria-pressed={selected === i}
            onClick={() => choose(i)}
          >
            <Icon />
            {label}
            <strong>{fmt(n)}</strong>
            <small>{unit}</small>
          </button>
        ))}
      </div>
      <div className="stageinfo">
        <b>{node.label}</b>
        <ChevronRight size={16} />
        <p>{node.info}</p>
      </div>
      <footer>
        <span>
          Silver {fmt(b.silver)} · Gold {fmt(b.gold)}
        </span>
        <small>
          {b.errors
            ? b.errors + " failed checks"
            : fmt(d.spark_windows) + " Spark windows"}
        </small>
      </footer>
    </section>
  );
}
export function Evidence({ r, d }: { r: Report; d: Data }) {
  const v = r.review;
  const [step, seek] = useState(-1);
  const t = r.timeline[step] || r.timeline.at(-1);
  return (
    <div className="review">
      {t && (
        <section className="chronology">
          <b>Incident timeline</b>
          <small>
            {timestamp(d, t.tick)} IST · {t.lag}s lag · {t.delay}s delay ·{" "}
            {t.runtime.toFixed(1)} ms processing
          </small>
          <div>
            {r.timeline.map((point, i) => (
              <button
                key={point.tick}
                aria-pressed={point.tick === t.tick}
                aria-label={"Inspect tick " + point.tick}
                onClick={() => seek(i)}
              >
                <span
                  style={{
                    height: Math.min(40, 6 + point.lag / 6),
                    background: point.lag > 120 ? "var(--gold)" : "var(--mint)",
                  }}
                />
              </button>
            ))}
          </div>
        </section>
      )}
      <div className="evidenceGrid">
        <section>
          <details className="observations" open>
            <summary>
              Observations · {Object.keys(v.observations).length}
            </summary>
            {Object.entries(v.observations).map(([k, x]) => (
              <p key={k}>
                {v.verified.includes(k) && <CheckCircle2 size={14} />} {x}
              </p>
            ))}
            {!Object.keys(v.observations).length && <p>No verified anomaly.</p>}
          </details>
        </section>
        <section>
          <b>Competing explanations</b>
          {v.hypotheses.map((h) => (
            <details key={h.id} className="hypothesis">
              <summary>
                {h.label}
                <small data-level={h.confidence}>
                  ● {h.confidence} confidence
                </small>
              </summary>
              <b>Supporting evidence</b>
              {h.refs.map((k) => (
                <p key={k}>{v.observations[k]}</p>
              ))}
              <b className="counter">Counterevidence</b>
              <p>
                {h.counter.join(" ") ||
                  "No conflicting measurement in this sample."}
              </p>
              <b>Uncertainty</b>
              <p>{h.uncertainty}</p>
              <b>Check</b>
              <p>{h.check}</p>
            </details>
          ))}
          {!v.hypotheses.length && <p>No supported explanation.</p>}
        </section>
      </div>
      <p className={v.abstain ? "warn" : "ok"}>
        {v.abstain ? "Attribution withheld · " : ""}
        {v.reason || "Root cause unconfirmed."}
      </p>
      <p>
        <b>Next check</b> · {v.recommendation}
      </p>
    </div>
  );
}
