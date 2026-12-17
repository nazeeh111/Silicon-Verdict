"""Score the retained voltages under the registered resolution and veto rules."""

from itertools import pairwise

from asic.controlpreload import graph
from characterization.aliases import readout as base
from characterization.transient import cone
from manufacturing.records import digest, formatted, require

from . import decks

SITES = (*range(48), *range(112, 124))
LANES = tuple(range(6, 14))


def channels():
    return {
        "clk",
        "current",
        *(f"{i}_{tag}" for i in range(124) for tag in ("Q", "CLK")),
    }


def bits(values):
    require(len(values) == 16 and values[-1] >> 4 == 10, "status width")
    return [values[i // 8] >> (i % 8) & 1 for i in range(124)]


def oracle(entry):
    a, b, monitor = entry["a"], entry["b"], entry["monitor"]
    policy = "broadcast" if entry["trial"] == "sham" else "private"
    require(monitor == (b if policy == "broadcast" else 1), "bad private stimulus")
    launch, first, second, _ = graph.state(entry["mode"], policy, a, b)
    return {
        "reset": bits([0] * 15 + [160]),
        "load": bits([b] * 15 + [168]),
        "write": bits([b] * 3 + [monitor] + [b] * 11 + [168]),
        "arm": bits(launch),
        "launch": bits(first),
        "final": bits(second),
    }


def times(entry):
    end = decks.LAUNCH + entry["period_ps"]
    return [
        ("reset", 2850),
        ("load", 8300),
        ("write", 12500),
        ("arm", decks.LAUNCH - 500),
        ("launch", end - 100),
        *(("final", end + x) for x in (2500, 2750, 3000)),
    ]


def classify(samples, edges, entry):
    require(len(samples) == 8 and all(len(z) == 124 for z in samples), "missing states")
    want = oracle(entry)
    veto = {
        k: [i for i in range(124) if state[i] != want[k][i]]
        for (k, _), state in zip(times(entry)[:5], samples[:5], strict=True)
    }
    final = base.consensus(samples[5:])
    veto["controls"] = [j for j in SITES if final[j] != want["final"][j]]
    veto["clock"] = sorted(k for k, v in edges.items() if v["valid"] is not True)
    return {
        "valid": not any(veto.values()),
        "veto": veto,
        "settled": final,
        "expected": want["final"],
    }


def read(data, columns, entry):
    require(len(columns) == 250 and set(columns) == channels(), "different channels")
    labels = {name: i + 1 for i, name in enumerate(columns)}
    stamps = [v[0] * 1e12 for v in data]
    require(
        stamps[0] == 0
        and abs(stamps[-1] - entry["end_ps"]) < 0.1
        and all(0 < y - x < 10 for x, y in pairwise(stamps)),
        "wrong coverage",
    )
    shots = [base.snapshot(data, stamps, labels, t) for _, t in times(entry)]
    last = decks.LAUNCH + entry["period_ps"]
    schedule = [*decks.PRE, decks.LAUNCH, last]
    edges = {
        k: base.crossing_pairs(data, v, schedule)
        for k, v in labels.items()
        if k == "clk" or k.endswith("_CLK")
    }
    require(len(edges) == 125, "missing clock pin")
    high = min(1000, entry["period_ps"] / 2)
    require(
        edges["clk"]["up_fs"] == [1000 * t for t in schedule]
        and edges["clk"]["down_fs"]
        == [
            int(1000 * (t + (1000 if i < 4 else high))) for i, t in enumerate(schedule)
        ],
        "changed clock stimulus",
    )
    return {
        **classify([s["states"] for s in shots], edges, entry),
        "samples": shots,
        "edges": edges,
        "clocks_sha256": digest(formatted(edges)),
        "rail_aJ": cone.charge(
            data, labels["current"], 1.2, decks.LAUNCH - 250, last + 3000
        ),
    }


def word(values, lane):
    b = values[8 * lane : 8 * lane + 8]
    return None if None in b else sum(x << j for j, x in enumerate(b))


def combine(observations, entry):
    require(set(observations) == set(decks.QUALITY), "resolution coverage")
    a, b = [observations[k] for k in decks.QUALITY]
    require(
        a["expected"] == b["expected"] == oracle(entry)["final"], "reference mismatch"
    )
    valid = a["valid"] and b["valid"]
    agreed = base.consensus([a["settled"], b["settled"]])
    expected = a["expected"]
    offset = entry["bit"]
    require(offset in (3, 4, 7), "unknown endpoint")
    lanes = []
    for j in LANES:
        index = j * 8 + offset
        got = word(agreed, j)
        want = word(expected, j)
        lanes.append(
            {
                "lane": j,
                "observed": got,
                "expected": want,
                "selected_bit": agreed[index],
                "bit_pass": agreed[index] == expected[index]
                if valid and agreed[index] is not None
                else None,
                "byte_pass": got == want if valid and got is not None else None,
            }
        )
    return {
        "valid": valid,
        "veto": [a["veto"], b["veto"]],
        "resolution_disagreements": [
            j for j in range(124) if a["settled"][j] != b["settled"][j]
        ],
        "unresolved": [j for j, v in enumerate(agreed) if v is None],
        "lanes": lanes,
        "rail_aJ": [a["rail_aJ"], b["rail_aJ"]],
    }
