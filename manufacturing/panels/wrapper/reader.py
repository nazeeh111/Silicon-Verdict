"""Standalone verifier for the published 26b and 27a window decisions.

No project imports, solver or cell library. Can be copied with records/ to
cross-check a second reader against the archived grid of integer areas.
"""

import json
from hashlib import sha256
from pathlib import Path

BASE = Path(__file__).resolve().parent / "records"
TILE = 202080 * 154980
WINDOW = 800000**2
PINS = {
    "26b/26b.json": "1ed4566f240d4117662d7195cc617f87b41bd62df8b8c603dd8817ccdff879e1",
    "27a/27a.json": "01b40bdb8a18bc9865e3b664aeb17eb330d5a3fd44549e491fdd21f97368a1d6",
    "26b/26b-map.json": "35153ae6d3595ea574cd20630d15c2d5a41f77a231a7e5b2f9063fa9865ac996",
    "27a/27a-map.json": "fe3645b9d0169438271014fbaa729868f6690dbb9164e2ae05b7625b41b85608",
    "27a/enclosure.json": "d652a5241223cced42c181d0a8737b6022baf085fddf7e69d17424dd62de8f43",
}


def check(v, reason):
    if not v:
        raise ValueError(reason)


def read(file):
    data = (BASE / file).read_bytes()
    if file in PINS:
        check(sha256(data).hexdigest() == PINS[file], "unknown measurement")
    obj = json.loads(data)
    check(
        obj["physical"] is obj["approved"] is obj["project_present"] is False,
        "not a chip observation",
    )
    return obj


def scan(rows, n, border):
    """Keep rolling column sums, then slide across each band."""
    m = len(rows[0])
    hist = [0] * m
    low = None
    high = None
    count = 0
    for j, row in enumerate(rows):
        if j >= n:
            hist = [a + b - c for a, b, c in zip(hist, row, rows[j - n], strict=True)]
        else:
            hist = [a + b for a, b in zip(hist, row, strict=True)]
        y = j - n + 1
        if y < border or j >= len(rows) - border:
            continue
        rolling = sum(hist[: n - 1])
        for x in range(m - n + 1):
            rolling += hist[x + n - 1]
            if border <= x and x + n <= m - border:
                if low is None or rolling < low[0]:
                    low = [rolling, x - border, y - border]
                if high is None or rolling > high[0]:
                    high = [rolling, x - border, y - border]
                count += 1
            rolling -= hist[x]
    return low, high, count


def verify(summary, low, high, point_low, point_high, denominator, limits):
    # Compare against integer percentage thresholds by direct multiplication.
    k = 0
    left, right = limits
    while (
        100 * (low - k * TILE) > left * denominator
        and 100 * (high + k * TILE) < right * denominator
    ):
        k += 1
    t = 0
    while (
        100 * (point_low - t * TILE) > left * denominator
        and 100 * (point_high + t * TILE) < right * denominator
    ):
        t += 1
    check(t >= k, "non-nested extrema")
    call = "certified" if k >= 3 else "counterexample" if t <= 2 else "unresolved"
    check(
        summary["certified_tiles"] == (k - 1 if k else None)
        and summary["first_witness_at_most"] == t
        and summary["after_lower"] == max(0, low - 2 * TILE)
        and summary["after_upper"] == min(denominator, high + 2 * TILE)
        and summary["two"] == call
        and summary["nm2"] == denominator
        and summary["budget"] == 2 * TILE
        and 100 * summary["base_margin"]
        == min(100 * low - left * denominator, right * denominator - 100 * high),
        "budget test",
    )
    return k, t


def evaluate(data, answer, residual):
    rows = data["cells_nm2"]
    check(
        data["pitch_nm"] == 10000
        and all(type(v) is int and 0 <= v <= 10**8 for r in rows for v in r),
        "units",
    )
    original = read(data["role"] + "/" + data["role"] + ".json")["measurements"]
    for stats, (q, coarse) in zip(data["statistics"], original["tiles"], strict=True):
        x, y, r, t = [p // 10000 for p in q]
        total = sum(sum(row[x:r]) for row in rows[y:t])
        if "omitted" in data:
            check(total == stats[1] and stats[2] == coarse[-1], "clipped rectangle")
        else:
            check(total == coarse[-1], "cell conservation")
    lo, _, domains = scan(rows, 79, 1)
    _, hi, domains2 = scan(rows, 81, 0)
    mn, mx, points = scan(rows, 80, 0)
    check(
        domains == domains2
        and answer["extrema"]
        == {
            "interior": lo,
            "exterior": hi,
            "grid_min": mn,
            "grid_max": mx,
            "domains": domains,
            "anchors": points,
        },
        "different extrema",
    )
    base = sum(map(sum, rows))
    area = len(rows) * len(rows[0]) * 10**8
    check(
        answer["retained_nm2"] == base
        and answer["unknown_upper_nm2"] == residual
        and base <= original["totals_nm2"][-1] <= base + residual,
        "material bracket",
    )
    d, u = verify(
        answer["global"], base, base + residual, base + residual, base, area, (35, 60)
    )
    e, v = verify(
        answer["local"],
        lo[0],
        hi[0] + residual,
        mn[0] + residual,
        mx[0],
        WINDOW,
        (25, 75),
    )
    k = min(d, e)
    call = (
        "certified" if k >= 3 else "counterexample" if min(u, v) <= 2 else "unresolved"
    )
    check(
        answer["certified_tiles"] == (k - 1 if k else None) and call == answer["two"],
        "final decision",
    )
    print(
        data["role"],
        domains,
        "continuous position cells",
        points,
        "lattice points",
        call,
    )


def main():
    result = read("decisions.json")
    nominal = result["original"]
    for role in ("26b", "27a"):
        obj = read(role + "/" + role + "-map.json")
        row = nominal[role]
        stats = obj["statistics"]
        check(
            [
                sum(any(z["non_orthogonal"]) for z in stats),
                sum(z["mismatches"] for z in stats),
                sum(z["difference"] for z in stats),
            ]
            == [
                row["nonrectangular_blocks"],
                row["cell_mismatches"],
                row["net_difference_nm2"],
            ],
            "history",
        )
        check(
            obj["exact"] is (role == "26b")
            and (row["status"] == "admitted") == obj["exact"],
            "admission",
        )
        if role == "26b":
            evaluate(obj, row["analysis"], 0)
        else:
            check(
                row["analysis"] is None and row["status"] == "withheld",
                "initial result was not withheld",
            )
    limited = read("27a/enclosure.json")
    twice = sum(v[1] for v in limited["omitted"].values())
    check(
        twice == limited["area2"]
        and len(limited["omitted"]) == result["separate_27a"]["distinct_omissions"],
        "omissions",
    )
    evaluate(limited, result["separate_27a"], (twice + 1) // 2)


if __name__ == "__main__":
    main()
