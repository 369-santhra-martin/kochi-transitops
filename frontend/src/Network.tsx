import { useState, memo, useRef } from "react";
import {
  TrainFront,
  Ship,
  BusFront,
  Plus,
  Minus,
  Maximize2,
  Minimize2,
  X,
  LocateFixed,
} from "lucide-react";
import { Data, colors, names, Mode, clock } from "./types";
const symbols = { metro: TrainFront, water: Ship, bus: BusFront };
const land = `M-40 -260H231L228 22 192 83 188 100 168 138 151 170 121 194 82 209 49 181 71 130 99 90 135 6 124 -8 83 65 40 150 15 168 -30 167Z
M262 -40L310 -40 298 14 307 40 285 85 250 132 235 166 180 185 162 171 212 108 209 99 239 42Z
M345 -30L401 -30 388 47 359 92 311 147 267 166 282 131 329 79 320 35Z
M452 -260H1950V860H441L449 470 431 441 432 406 408 379 422 343 413 303 429 283 413 268 429 220 412 188 421 155 408 116 428 86 418 49Z
M-120 322L43 282 92 252 131 250 163 260 182 288 226 302 248 335 244 388 260 424 242 449 268 513 259 560H58L39 463 9 405 -20 398Z
M308 226L326 260 329 313 370 357 386 409 373 473 352 481 330 455 333 416 314 388 293 350 309 315 298 279Z
M248 224L278 214 300 223 285 267 263 259Z
M365 171L390 167 397 208 380 220 354 218Z`;
const labels: [number, number, string][] = [
  [99, 105, "VYPIN"],
  [130, 321, "FORT KOCHI"],
  [181, 403, "MATTANCHERRY"],
  [327, 377, "WILLINGDON"],
  [327, 391, "ISLAND"],
  [540, 264, "ERNAKULAM"],
  [680, 82, "EDAPPALLY"],
  [558, 156, "KALOOR"],
  [758, 384, "VYTTILA"],
  [799, 99, "KAKKANAD"],
  [560, 462, "THEVARA"],
  [490, 78, "PACHALAM"],
  [770, 268, "PALARIVATTOM"],
];
const Base = memo(function Base() {
  return (
    <>
      <defs>
        <pattern
          id="blocks"
          width="146"
          height="109"
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(-23)"
        >
          <rect width="146" height="109" fill="#1b363c" />
          {Array.from({ length: 60 }, (_, i) => (
            <rect
              key={i}
              x={(i % 10) * 14.6 + 1}
              y={Math.floor(i / 10) * 18 + 1}
              rx="1"
              width={8 + (i % 5)}
              height={10 + ((i * 7) % 6)}
              fill={["#234047", "#203b42", "#1d393e", "#213f42"][i % 4]}
            />
          ))}
          <path
            d="M0 0H146V109H0ZM0 36H115V109M45 0V109M0 72H146M88 0V72M15 36V109"
            stroke="#2d4a50"
            fill="none"
            strokeWidth="1.2"
          />
        </pattern>
        <clipPath id="land">
          <path d={land} />
        </clipPath>
      </defs>
      <rect x="-600" y="-450" width="2100" height="1400" fill="#0c222c" />
      <path d={land} stroke="#173541" strokeWidth="13" fill="url(#blocks)" />
      <path d={land} stroke="#385359" strokeWidth="2" fill="url(#blocks)" />
      <g clipPath="url(#land)">
        <path
          d="M765 -10Q738 56 781 173T789 355T876 560M912 260Q724 300 719 357T602 520M685 -10Q643 86 565 84T400 113"
          stroke="#102d36"
          strokeWidth="9"
          fill="none"
        />
        {Array.from({ length: 25 }, (_, i) => (
          <path
            key={i}
            d={`M${i * 41 - 50} -20l-25 130 34 165 -8 95 49 134 M-30 ${i * 24}l220 -40 300 20 90 -40 340 75`}
            stroke="#375157"
            fill="none"
            strokeWidth={i % 3 === 0 ? 2 : 0.8}
          />
        ))}
        <path
          d="M459 0L525 146 524 189 641 289 835 311 903 277M423 254L574 312 709 300 884 215M712 -30L651 155 726 208 698 285 675 487M472 482L530 351 599 295 650 195 816 162M62 252L146 328 162 420 210 502M36 180L142 129L197 -10"
          stroke="#496066"
          fill="none"
          strokeWidth="2.6"
        />
      </g>
      <text
        x="205"
        y="240"
        transform="rotate(-16 205 240)"
        fill="#6693a4"
        fontSize="13"
        fontStyle="italic"
        letterSpacing="2"
      >
        Kochi Harbour
      </text>
      <text
        x="410"
        y="315"
        transform="rotate(80 410 315)"
        fill="#6693a4"
        fontSize="11"
        fontStyle="italic"
        letterSpacing="2"
      >
        Vembanad
      </text>
    </>
  );
});
export function Network({ d }: { d: Data }) {
  const [active, set] = useState<Mode[]>(["metro", "water", "bus"]);
  const [selected, pick] = useState("");
  const [large, expand] = useState(false);
  const [z, zoom] = useState(1);
  const [pan, move] = useState([0, 0]);
  const drag = useRef<number[] | null>(null);
  const vehicles = d.vehicles.filter((v) => active.includes(v.mode));
  const current = vehicles.find((v) => v.vehicle_id === selected);
  return (
    <section
      className={"panel network " + (large ? "expanded" : "")}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          if (selected) pick("");
          else expand(false);
        }
        if (z > 1 && e.key.startsWith("Arrow")) {
          e.preventDefault();
          const [dx, dy] = (
            {
              ArrowLeft: [45, 0],
              ArrowRight: [-45, 0],
              ArrowUp: [0, 45],
              ArrowDown: [0, -45],
            } as Record<string, number[]>
          )[e.key];
          const clamp = (n: number, max: number) =>
            Math.min(max, Math.max(-max, n));
          move([
            clamp(pan[0] + dx, 450 * (z - 1)),
            clamp(pan[1] + dy, 250 * (z - 1)),
          ]);
        }
      }}
    >
      <header>
        <h2>Network map</h2>
        <div className="filters">
          {(Object.keys(names) as Mode[]).map((m) => {
            const Icon = symbols[m];
            return (
              <button
                key={m}
                style={{
                  color: active.includes(m) ? colors[m] : "var(--muted)",
                }}
                aria-pressed={active.includes(m)}
                onClick={() =>
                  set(
                    active.includes(m)
                      ? active.filter((i) => i !== m)
                      : [...active, m],
                  )
                }
              >
                <Icon size={15} />
                {names[m]}
              </button>
            );
          })}
        </div>
        <button
          aria-label={large ? "Collapse map" : "Expand map"}
          className="icon"
          onClick={() => expand(!large)}
        >
          {large ? <Minimize2 /> : <Maximize2 />}
        </button>
      </header>
      <div className="map">
        <svg
          className="geo"
          viewBox="0 0 900 500"
          preserveAspectRatio="xMidYMid meet"
          onPointerDown={(e) => {
            if (z > 1) {
              drag.current = [e.clientX, e.clientY, ...pan];
              e.currentTarget.setPointerCapture(e.pointerId);
            }
          }}
          onPointerMove={(e) => {
            if (drag.current) {
              const [x, y, a, b] = drag.current;
              const k = Math.max(
                900 / e.currentTarget.clientWidth,
                500 / e.currentTarget.clientHeight,
              );
              const clamp = (n: number, m: number) =>
                Math.min(m, Math.max(-m, n));
              move([
                clamp(a + (e.clientX - x) * k, 450 * (z - 1)),
                clamp(b + (e.clientY - y) * k, 250 * (z - 1)),
              ]);
            }
          }}
          onPointerUp={() => (drag.current = null)}
          onPointerCancel={() => (drag.current = null)}
        >
          <g
            transform={`translate(${pan[0] + 450} ${pan[1] + 250}) scale(${z}) translate(-450 -250)`}
          >
            <Base />
            {Object.entries(d.routes).map(
              ([id, [m, , points]]) =>
                active.includes(m) && (
                  <g
                    key={id}
                    opacity={current && current.route_id !== id ? 0.34 : 1}
                  >
                    <polyline
                      points={points.join(" ")}
                      fill="none"
                      stroke="#092127"
                      strokeWidth="8"
                      strokeLinejoin="round"
                    />
                    <polyline
                      points={points.join(" ")}
                      fill="none"
                      stroke={colors[m]}
                      strokeWidth={current?.route_id === id ? 6 : 3.6}
                      strokeDasharray={m === "water" ? "9 6" : undefined}
                      strokeLinejoin="round"
                    />
                    {points.map(([x, y], i) => (
                      <circle
                        key={i}
                        cx={x}
                        cy={y}
                        r="4"
                        fill="#11262b"
                        stroke={colors[m]}
                        strokeWidth="2"
                      />
                    ))}
                  </g>
                ),
            )}
            {labels.map(([x, y, t]) => (
              <text
                key={t}
                x={x}
                y={y}
                textAnchor="middle"
                fill="#c2d5d8"
                stroke="#122c33"
                strokeWidth="4"
                paintOrder="stroke"
                fontWeight="650"
                fontSize={t === "ERNAKULAM" ? 16 : 12.8}
                letterSpacing="1.3"
              >
                {t}
              </text>
            ))}
            {vehicles.map((v) => {
              const Icon = symbols[v.mode];
              const big =
                v.vehicle_id.endsWith("01") ||
                (v.vehicle_id.endsWith("04") && v.mode !== "water") ||
                selected === v.vehicle_id;
              return (
                <g
                  key={v.vehicle_id}
                  className="marker"
                  opacity={
                    current && current.route_id !== v.route_id ? 0.45 : 1
                  }
                  tabIndex={0}
                  role="button"
                  aria-label={v.vehicle_id}
                  onPointerDown={(e) => e.stopPropagation()}
                  onClick={() => pick(v.vehicle_id)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      pick(v.vehicle_id);
                    }
                  }}
                  style={{
                    transform: `translate(${v.x}px,${v.y}px)`,
                    transitionDuration:
                      (d.state.speed ? 3.8 / d.state.speed : 0) + "s",
                  }}
                >
                  <title>
                    {v.vehicle_id} · {v.stop}
                  </title>
                  <circle
                    r={big ? 24 : 13}
                    fill={colors[v.mode]}
                    opacity=".17"
                  />
                  <circle
                    r={big ? 16 : 6}
                    stroke={selected === v.vehicle_id ? "white" : "#10272e"}
                    strokeWidth="2.6"
                    fill={colors[v.mode]}
                  />
                  {big && (
                    <Icon
                      color="#11262d"
                      x="-10"
                      y="-10"
                      size={20}
                      strokeWidth={2.4}
                    />
                  )}
                </g>
              );
            })}
          </g>
        </svg>
        <div className="zoom">
          <button
            aria-label="Zoom in"
            onClick={() => zoom(Math.min(3, z + 0.5))}
          >
            <Plus />
          </button>
          <button
            aria-label="Zoom out"
            onClick={() => {
              zoom(Math.max(1, z - 0.5));
              move([0, 0]);
            }}
          >
            <Minus />
          </button>
          <button
            aria-label="Recenter"
            onClick={() => {
              zoom(1);
              move([0, 0]);
            }}
          >
            <LocateFixed />
          </button>
        </div>
        <span className="mapkey">{vehicles.length} vehicles · Schematic</span>
        {!vehicles.length && (
          <div className="popup">Select a mode to show vehicles</div>
        )}
        {current && (
          <div className="popup">
            <button
              className="icon"
              aria-label="Close details"
              onClick={() => pick("")}
            >
              <X />
            </button>
            <b style={{ color: colors[current.mode] }}>
              {current.vehicle_id} · {names[current.mode]}
            </b>
            <p>
              <b style={{ color: colors[current.mode] }}>{current.route_id}</b>{" "}
              · {d.routes[current.route_id][1]}
            </p>
            <div className="loadbar">
              <span
                style={{
                  width: (100 * current.passengers) / current.capacity + "%",
                  background: colors[current.mode],
                }}
              />
            </div>
            {current.kind === "arrival" ? "At" : "Next"} {current.stop} ·{" "}
            {clock(current.eta)} IST
            <br />
            {current.passengers} / {current.capacity} aboard · {current.delay}s
            delay
            <br />
            {current.lat.toFixed(4)}° N, {current.lon.toFixed(4)}° E
            <details>
              <summary>Route details</summary>
              <p>{d.routes[current.route_id][3].join(" → ")}</p>
              {
                vehicles.filter((v) => v.route_id === current.route_id).length
              }{" "}
              reporting ·{" "}
              {
                vehicles.filter(
                  (v) => v.route_id === current.route_id && v.delay > 180,
                ).length
              }{" "}
              delayed
            </details>
          </div>
        )}
      </div>
    </section>
  );
}
