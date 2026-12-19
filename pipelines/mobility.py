"""Seeded route simulator. Schematic coordinates are projected onto approximate Kochi bounds."""

import math
import random
from datetime import datetime, timezone

BASE = int(datetime(2026, 3, 18, 3, 30, tzinfo=timezone.utc).timestamp())
MODES = ("metro", "water", "bus")
PROFILES = ("mixed", "normal", "delay", "schema", "lag", "duplicates", "crowding")
# Each path follows a corridor, with stops on selected vertices.
ROUTES = {
    "M1": (
        "metro",
        "Aluva – Vyttila",
        [
            (730, -10),
            (727, 49),
            (660, 96),
            (613, 119),
            (560, 183),
            (496, 203),
            (472, 240),
            (485, 300),
            (540, 344),
            (638, 350),
            (677, 410),
            (735, 490),
        ],
        ["Aluva", "Edappally", "Kaloor", "MG Road", "Kadavanthra", "Vyttila"],
    ),
    "W1": (
        "water",
        "Fort Kochi – High Court",
        [
            (122, 263),
            (158, 218),
            (201, 202),
            (270, 199),
            (321, 183),
            (355, 149),
            (417, 140),
        ],
        ["Fort Kochi", "Vypin", "High Court"],
    ),
    "W2": (
        "water",
        "Mattancherry – Marine Drive",
        [(246, 345), (289, 331), (309, 278), (339, 253), (360, 231), (422, 224)],
        ["Mattancherry", "Willingdon", "Marine Drive"],
    ),
    "B1": (
        "bus",
        "Thevara – Kakkanad",
        [
            (457, 503),
            (461, 413),
            (448, 340),
            (446, 254),
            (479, 189),
            (490, 132),
            (556, 109),
            (624, 143),
            (686, 180),
            (758, 175),
            (842, 116),
        ],
        ["Thevara", "Ernakulam", "Kaloor", "Palarivattom", "Kakkanad"],
    ),
    "B2": (
        "bus",
        "Fort Kochi – Vyttila",
        [
            (87, 282),
            (138, 287),
            (184, 334),
            (198, 401),
            (251, 432),
            (311, 425),
            (398, 392),
            (500, 374),
            (570, 407),
            (644, 416),
            (717, 395),
            (802, 424),
        ],
        ["Fort Kochi", "Mattancherry", "Island", "Ravipuram", "Vyttila", "Thykoodam"],
    ),
}


def fleet():
    return [
        {
            "id": f"{r}-{i + 1:02d}",
            "route": r,
            "mode": mode,
            "capacity": cap,
            "index": i,
            "count": n,
        }
        for r, (mode, *_) in ROUTES.items()
        for n, cap in [dict(metro=(10, 975), water=(4, 100), bus=(9, 55))[mode]]
        for i in range(n)
    ]


FLEET = fleet()
BY_ID = {v["id"]: v for v in FLEET}


def vehicle(v, tick, profile="mixed", seed=71):
    vid = v["id"]
    route = v["route"]
    mode = v["mode"]
    _, _, points, stops = ROUTES[route]
    rng = random.Random(f"{seed}-{vid}")
    period = dict(metro=60, water=40, bus=68)[mode]
    phase = (tick + v["index"] * 2 * period / v["count"] + rng.random()) % (2 * period)
    distance = period - abs(period - phase)
    pos = distance * (len(points) - 1) / period
    j = min(int(pos), len(points) - 2)
    x, y = [round(a + (b - a) * (pos - j), 3) for a, b in zip(points[j], points[j + 1])]
    load = 0.54 + 0.19 * math.sin(tick / 11 + phase / 17) + rng.uniform(-0.18, 0.18)
    delay = max(
        0, int(65 + 90 * math.sin(tick / 9 + v["index"]) + rng.uniform(-45, 45))
    )
    if (
        route == "B1"
        and v["index"] < 3
        and (profile == "delay" or profile == "mixed" and tick % 40 >= 14)
    ):
        delay += 355
    if (
        route == "M1"
        and v["index"] < 2
        and (profile == "crowding" or profile == "mixed" and tick % 40 >= 23)
    ):
        load = 0.96
    rng.seed(f"{seed}:{vid}:{tick}")
    timestamp = BASE + tick * 30
    lag = rng.randint(1, 7)
    if vid == "W1-01" and (profile == "lag" or profile == "mixed" and tick % 40 >= 30):
        lag = 165 + rng.randrange(50)
    stop = distance * (len(stops) - 1) / period
    arrival = abs(stop - round(stop)) < 0.5 * (len(stops) - 1) / period
    target = (
        round(stop) if arrival else math.ceil(stop) if phase < period else int(stop)
    )
    return dict(
        provenance="synthetic",
        event_id=f"{seed}:{tick}:{vid}",
        vehicle_id=vid,
        mode=mode,
        route_id=route,
        event_sec=timestamp,
        ingest_sec=timestamp + lag,
        lat=round(10.076 - y * 0.0003, 6),
        lon=round(76.209 + x * 0.00017, 6),
        x=x,
        y=y,
        passengers=round(v["capacity"] * load),
        capacity=v["capacity"],
        delay=delay,
        kind="arrival" if arrival else "position",
        stop=stops[target],
        eta=timestamp + round(abs(target - stop) * period * 30 / (len(stops) - 1)),
    )


def batch(tick, profile="mixed", seed=71):
    if profile not in PROFILES:
        raise ValueError("unknown profile")
    for v in FLEET:
        event = vehicle(v, tick, profile, seed)
        if v["id"] == "B2-01" and (
            profile == "schema" or profile == "mixed" and tick % 40 == 10
        ):
            event["lon"] = None
        yield event
        if v["id"] == "W2-01" and (
            profile == "duplicates" or profile == "mixed" and tick % 40 == 6
        ):
            yield event


def valid(e):
    import json

    from stream_engine import parse

    parse(json.dumps(e))
    if (
        e["mode"] not in MODES
        or ROUTES[e["route_id"]][0] != e["mode"]
        or not isinstance(e["vehicle_id"], str)
        or BY_ID[e["vehicle_id"]]["route"] != e["route_id"]
        or BY_ID[e["vehicle_id"]]["capacity"] != e["capacity"]
        or any(
            type(e[k]) is not int or not 0 <= e[k] <= 2**31 - 1
            for k in ("delay", "passengers", "capacity")
        )
        or any(type(e[k]) not in (int, float) for k in ("lat", "lon"))
        or not -90 <= e["lat"] <= 90
        or not -180 <= e["lon"] <= 180
        or not 0 <= e["passengers"] <= e["capacity"]
        or e["capacity"] <= 0
        or e["delay"] < 0
    ):
        raise ValueError("invalid telemetry")
    return e
