"""Read every state pin, rejecting invalid clocks and ambiguous rails."""

from bisect import bisect_left
from itertools import pairwise

from asic.fourway import logic
from characterization.transient import cone, sampling
from characterization.transient import simulator as sim
from manufacturing.records import digest, formatted, require

from . import decks as d

TIMES = (2500, 2750, 3000)
FILTERS = range(6, 14)
BIT = 3
N = 124
V = 1.2


def oracle(row, n):
    a, b = row["a"], row["preload"]
    method = [0, 1, 1, 0, 2, 3, 3, 2]
    flip = int(row["mode"] == "exchange4")
    q = [b] * 15 + [160]
    for _ in range(n):
        f, g = q[2:4]
        q[0] = a
        q[1] ^= a
        q[2] = (f * 2 + int(f < 128)) & 255
        q[3] = (g >> 1) + 128 * int(g % 2 == 0)
        q[4] ^= 255
        q[5] = 255 - a
        for k, m in enumerate(method, 6):
            if row["mask"] & (1 << (m ^ flip)):
                q[k] = (21 * a + 25 * q[k]) & 255
        q[14] ^= a
        q[15] = 160 + 2 * (q[15] & 7) + 1
    require(q == logic.answer(row["mode"], a, b, n, row["mask"]), "second state model")
    return [(q[j // 8] >> (j % 8)) & 1 for j in range(N)]


def crossing_pairs(data, j, schedule):
    up = sim.crossing(data, j, V / 2, True)
    down = sim.crossing(data, j, V / 2, False)
    valid = len(up) == len(down) == len(schedule)
    # Match every rise and fall with one source pulse before the next
    # rising edge. Latch a failure on extras, missing edges or bad order.
    if valid:
        for i, (t, r, f) in enumerate(zip(schedule, up, down, strict=True)):
            limit = schedule[i + 1] if i + 1 < len(schedule) else data[-1][0] * 1e12
            valid &= t - 1 <= r < f < limit
    return {
        "up_fs": [round(t * 1000) for t in up],
        "down_fs": [round(t * 1000) for t in down],
        "valid": valid,
    }


def quantize(samples):
    bins = [sampling.decode(v) for v in samples]
    return bins[0] if len(set(bins)) == 1 else None


def snapshot(data, times, cols, t):
    i = bisect_left(times, t)
    require(0 < i < len(times), "sample outside trace")
    j = i if t == times[i] else i - 1
    low, high = times[j], times[i]
    require(low <= t <= high and high - low <= 10, "missing samples")
    weight = (t - low) / (high - low) if high > low else 0
    pairs = [
        (data[j][cols[f"{k}_Q"]] / V, data[i][cols[f"{k}_Q"]] / V) for k in range(N)
    ]
    triples = [(a, a + weight * (b - a), b) for a, b in pairs]
    return {
        "t_ps": t,
        "neighbors_fs": [round(1000 * low), round(1000 * high)],
        "states": [quantize(z) for z in triples],
        "samples_ppm": [[round(u * 1000000) for u in z] for z in triples],
    }


def fields(bits):
    require(len(bits) == N, "state vector")
    words = []
    for k in FILTERS:
        piece = bits[k * 8 : k * 8 + 8]
        words.append(
            None if None in piece else sum(v << i for i, v in enumerate(piece))
        )
    return {"bytes": words, "bit": [bits[k * 8 + BIT] for k in FILTERS]}


def classify(snapshot, expected):
    result = {}
    for name, v in fields(snapshot).items():
        result[name] = [
            None if a is None else a == b
            for a, b in zip(v, fields(expected)[name], strict=True)
        ]
    return result


def consensus(snapshots):
    return [a[0] if len(set(a)) == 1 else None for a in zip(*snapshots, strict=True)]


def wrong(bits, want, controls=False):
    return [
        i
        for i in range(N)
        if (not controls or i // 8 not in FILTERS) and bits[i] != want[i]
    ]


def trace(data, columns, row):
    labels = {name: i + 1 for i, name in enumerate(columns)}
    times = [v[0] * 1e12 for v in data]
    require(
        len(labels) == 258
        and times[0] == 0
        and abs(times[-1] - row["end_ps"]) < 0.1
        and all(0 < t - u < 10 for u, t in pairwise(times)),
        "trace length or grid",
    )
    launch = d.LAUNCH
    second = launch + row["period_ps"]
    clock = cone.preparation(launch)[0] + [launch, second]
    edges = {
        k: crossing_pairs(data, v, clock)
        for k, v in labels.items()
        if k == "clk" or k.endswith("_CLK")
    }
    require(len(edges) == 125, "clocks")
    top = edges["clk"]
    pulses = cone.table(250, row["period_ps"])[0]["clk"][1:]
    for key, value in (("up_fs", 1), ("down_fs", 0)):
        expected_fs = [int(t * 1000) for t, x in pulses if x == value]
        require(top[key] == expected_fs, "wrong delivered source")
    t0, t1, *after = [
        snapshot(data, times, labels, t)
        for t in [launch - 500, second - 100, *[second + j for j in TIMES]]
    ]
    final = consensus([v["states"] for v in after])
    gold = oracle(row, 2)
    veto = {
        "preload": wrong(t0["states"], oracle(row, 0)),
        "launch": wrong(t1["states"], oracle(row, 1)),
        "controls": wrong(final, gold, True),
        "clock": [k for k, e in edges.items() if not e["valid"]],
    }
    valid = not any(veto.values())
    state = fields(final)
    return {
        "valid": valid,
        "veto": veto,
        "settled": final,
        "observed": state,
        "verdict": classify(final, gold) if valid else None,
        "expected": fields(gold),
        "rail_aJ": cone.charge(data, labels["current"], V, launch - 250, second + 3000),
        "samples": [t0, t1, *after],
        "edges": edges,
        "clocks_sha256": digest(formatted(edges)),
    }


def combine(states, source):
    one, two = (states[k] for k in d.QUALITY)
    mask = source["mask"]
    valid = all(v["valid"] for v in (one, two))
    together = consensus([v["settled"] for v in (one, two)])
    expected = oracle(source, 2)
    active = fields(together)
    verdict = classify(together, expected) if valid else None
    return {
        "valid": valid,
        "known": None not in together,
        "mask": mask,
        "observed": active,
        "verdict": verdict,
        "expected": fields(expected),
        "differences": [i for i in range(N) if one["settled"][i] != two["settled"][i]],
        "all_correct": valid and together == expected,
        "rail_aJ": [one["rail_aJ"], two["rail_aJ"]],
        "controls": [one["veto"], two["veto"]],
    }
