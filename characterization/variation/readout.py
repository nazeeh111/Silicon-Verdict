"""Read a single frozen Q-to-D transient and preserve both numerical settings."""

from decimal import Decimal as D
from itertools import pairwise
from math import ceil, floor

from manufacturing.records import digest, require

from . import cohort as c
from . import slices as s


def exact(value):
    return D(str(value))


def ns_fs(value):
    return exact(value) * 10**15


def crossing(data, j, old):
    """A rise starts low. Include both time stamps even on a threshold tie."""
    require(type(old) is int and old in (0, 1), "direction")
    for point, goal in ((data[0], old), (data[-1], 1 - old)):
        value = point[j]
        require(
            (0.96 <= value <= 1.32 if goal else -0.12 <= value <= 0.24),
            "bad initial or final voltage",
        )
    changes = [(a, b) for a, b in pairwise(data) if (a[j] - 0.6) * (b[j] - 0.6) <= 0]
    require(1 <= len(changes) <= 2, "absent or repeated crossing")
    if len(changes) == 2:
        require(
            changes[0][1] is changes[1][0] and changes[0][1][j] == 0.6,
            "multiple crossings",
        )
    a, b = changes[0][0], changes[-1][1]
    require((b[j] > a[j]) != bool(old) and b[j] != a[j], "wrong polarity")
    start, end = ns_fs(a[0]), ns_fs(b[0])
    crossing_time = (
        ns_fs(changes[0][1][0])
        if len(changes) == 2
        else start
        + (end - start) * (D("0.6") - exact(a[j])) / (exact(b[j]) - exact(a[j]))
    )
    return floor(start), ceil(end), round(crossing_time)


def monitor(data, positions):
    source = positions["pattern"]
    columns = [source, positions["check0"], positions["check1"]]
    arrivals = []
    for j, k in enumerate(columns):
        low = 0 if j == 0 else 1
        pulses = [(r[0] * 1e12, (r[k] > 0.6) if r[k] != 0.6 else None) for r in data]
        stable = [(t, u) for t, u in pulses if u is not None]
        changes = [(x, y) for x, y in pairwise(stable) if x[1] != y[1]]
        require(
            len(changes) == 2 and int(stable[0][1]) == int(stable[-1][1]) == low,
            "bad calibration pulse",
        )
        mid = min(range(len(data)), key=lambda i: abs(data[i][0] * 1e12 - 1350))
        edge0 = crossing(data[: mid + 1], k, low)[2]
        edge1 = crossing(data[mid:], k, 1 - low)[2]
        arrivals.append([edge0, edge1])
    require(
        all(
            abs(t - z) <= 1 for t, z in zip(arrivals[0], (425000, 1475000), strict=True)
        ),
        "calibration stimulus",
    )
    times = [
        [x - y for x, y in zip(sample, arrivals[0], strict=True)]
        for sample in arrivals[1:]
    ]
    require(
        all(0 < v < 920000 for sample in times for v in sample),
        "unexpected control delay",
    )
    return times


def read(values, meta, job, packet):
    names = meta["columns"]
    require(
        names
        == [
            "pattern",
            "check0",
            "check1",
            *(k + str(i) for i in c.LANES for k in ("q", "d")),
        ]
        and names == packet["labels"],
        "trace channels",
    )
    positions = {name: i for i, name in enumerate(names, 1)}
    peak = 1000 * D(c.QUALITY[job["quality"]][1])
    require(
        values[0][0] == 0
        and abs(ns_fs(values[-1][0]) - s.END) <= 1
        and all(
            0 < (b[0] - a[0]) * 1e15 <= float(peak) + 0.1 for a, b in pairwise(values)
        ),
        "sampling grid",
    )
    calibration = monitor(values, positions)
    spread = max(abs(x - y) for x, y in zip(*calibration, strict=True))
    times = []
    for lane, p in zip(c.LANES, meta["lanes"], strict=True):
        require(lane == p["lane"], "lane order")
        a, b, q = crossing(values, positions[f"q{lane}"], p["q_before"])
        require(abs(q - s.CENTER) <= 1 and a <= s.CENTER <= b, "launch alignment")
        x, y, d = crossing(values, positions[f"d{lane}"], p["d_before"])
        require(s.CENTER < x <= d <= y < s.END, "early or truncated data")
        times.append([t - s.CENTER for t in (x, y, d)])
    return {
        "lanes_fs": times,
        "checks_fs": calibration,
        "spread_fs": spread,
        "qualified": (spread > 1) == (job["card"] == "local"),
        "rows": len(values),
        "wave_hash": digest(s.simulator.unpack(packet["wave"]).encode()),
    }


def merge(panel):
    """Retain a control veto and reject silent changes on an exact repeated seed."""
    seen = set()
    merged = []
    for card, n, seed, q in c.tags():
        if q != "base":
            continue
        pair = [panel[card, n, k] for k in c.QUALITY]
        signals = tuple(x["wave_hash"] for x in pair)
        if n == c.COUNT:
            require(
                all(panel[card, 0, k] == panel[card, n, k] for k in c.QUALITY),
                "failed repeated seed",
            )
            continue
        require(signals not in seen, "different trials produced the same waveform pair")
        seen.add(signals)
        spans = []
        difference = 0
        for u, v in zip(pair[0]["lanes_fs"], pair[1]["lanes_fs"], strict=True):
            difference = max(difference, abs(u[2] - v[2]))
            spans.append([min(u[0], v[0]), max(u[1], v[1])])
        merged.append(
            {
                "card": card,
                "index": n,
                "seed": seed,
                "intervals_fs": spans,
                "largest_setting_difference_fs": difference,
                "qualified": all(x["qualified"] for x in pair),
            }
        )
    require(len(merged) == 1 + 2 * c.COUNT, "number of draws")
    return merged
