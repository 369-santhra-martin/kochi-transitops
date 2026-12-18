export type Mode = "metro" | "water" | "bus";
export const colors = { metro: "#8de4c1", water: "#a7a8f5", bus: "#f4b66d" };
export const names = { metro: "Metro", water: "Water Metro", bus: "Bus" };
export type Vehicle = {
  vehicle_id: string;
  route_id: string;
  mode: Mode;
  x: number;
  y: number;
  delay: number;
  passengers: number;
  capacity: number;
  lat: number;
  lon: number;
  eta: number;
  kind: string;
  stop: string;
};
export type Metric = {
  tick: number;
  vehicles: number;
  riders: number;
  ontime: number;
  max_lag_seconds: number;
  events: number;
  delay: number;
  load: number;
  ms: number;
  duplicates: number;
  parse_errors: number;
};
export type Incident = {
  id: number;
  code: string;
  title: string;
  opened: number;
  last_seen: number;
  status: string;
  route: string | null;
  value: number;
  severity: string;
};
export type Data = {
  worker: boolean;
  in_flight: boolean;
  mode: string;
  run: null | {
    first_offset: number;
    last_offset: number;
    received: number;
    beam_ok: number;
    rejects: number;
    elapsed_ms: number;
  };
  spark_windows: number;
  balance: {
    bronze: number;
    silver: number;
    gold: number;
    pending: number;
    errors: number;
    matched: boolean;
    reasons: string[];
    invalid_spark: boolean;
    last_failure: string | null;
  };
  challenge: {
    cases: number;
    detection: number;
    negative_cases: number;
    false_positives: number;
    abstention_matches: number;
    hypotheses: number;
    references: number;
    supported: number;
  };
  base: number;
  state: {
    speed: number;
    profile: string;
    offset: number;
    tick: number;
    high: number;
  };
  series: Metric[];
  profiles: string[];
  vehicles: Vehicle[];
  incidents: Incident[];
  routes: Record<string, [Mode, string, [number, number][], string[]]>;
  counts: Record<string, number>;
  pending: number;
  gold: number;
  windows: {
    start: number;
    route: string;
    events: number;
    delay_sum: number;
    lag_sum: number;
    p95_delay: number | null;
    occupancy: number | null;
    engine: string;
    lag_change: number | null;
  }[];
  audit: { tick: number; action: string; target: number }[];
  evaluation: {
    baseline: number;
    matches: number;
    cases: number;
    median_ms: number;
    baseline_ms: number;
    provider: string;
  };
  assistant: string;
};
export type Report = {
  review: Review;
  tick: number;
  incident: number | null;
  timeline: { tick: number; runtime: number; delay: number; lag: number }[];
  answer: string;
  mode: string;
  latency_ms: number;
  tokens: number | null;
  trace: { tool: string; result: unknown }[];
  findings: {
    title: string;
    evidence: string;
    hypothesis: string;
    check: string;
  }[];
};
export const clock = (s: number) =>
  new Date((s + 19800) * 1000).toISOString().slice(11, 16);
export const fmt = (n: number) =>
  n.toLocaleString("en-US", { maximumFractionDigits: 1 });
export const timestamp = (d: Data, t: number) => clock(d.base + t * 30);
export type Review = {
  observations: Record<string, string>;
  verified: string[];
  hypotheses: {
    id: string;
    label: string;
    refs: string[];
    check: string;
    counter: string[];
    confidence: string;
    uncertainty: string;
  }[];
  abstain: boolean;
  reason: string | null;
  recommendation: string;
  selection?: string;
};
