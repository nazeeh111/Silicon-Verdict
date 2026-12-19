"""Classify every point in two nested uncertainty sets with integer bounds."""

import argparse
import gzip
import json
from collections import Counter

from ..shift import recount as audit
from . import edges as e
from .edges import HERE, require, sha

DEN = 10**9
GRID = tuple(10**k for k in range(8))


def abs_box(lo, hi):
    require(lo <= hi, "swapped endpoints")
    return max(0, lo, -hi), max(-lo, hi)


def bounds(row, p):
    """Scaled lower and upper bounds for min(loser minus winner)."""
    require(type(p) is int and 0 <= p < DEN, "invalid ppb")
    l, h, u, v, a, b, c, d = row
    require(
        (l <= h < 0 or 0 < l <= h) and 0 <= u <= v and 0 <= a <= b and 0 <= c <= d,
        "invalid support",
    )
    low, high = abs_box(l, h)
    require(v >= low, "support smaller than net difference")
    winner, loser = (b, d) if h < 0 else (d, b)
    residual = DEN - p
    lower = (DEN * low - p * v) * residual - p * p * loser
    upper = (DEN * high - p * u) * residual + p * p * winner
    require(lower <= upper, "margin bounds")
    return lower, upper


def independent(scores, p):
    small, large = sorted(scores)
    require(
        0 < small[0] <= small[1] < large[0] <= large[1], "unresolved point comparison"
    )
    low = (DEN - p) * large[0] - (DEN + p) * small[1]
    high = (DEN - p) * large[1] - (DEN + p) * small[0]
    return "stable" if low > 0 else "reversible" if high < 0 else "open"


def classify(row, scores):
    output = {}
    previous = None
    for t in GRID:
        separate = independent(scores, t)
        sure, possible = bounds(row, t)
        guarantee = sure > 0 or separate == "stable"
        if possible < 0 and previous is None:
            previous = t
        require(not (guarantee and previous), "incompatible certificates")
        status = "stable" if guarantee else "reversible" if previous else "open"
        output[t] = (status, separate, previous, guarantee and sure <= 0)
    return output


def distribution(raw, count):
    end = 65536 * e.OUT.size
    require(
        0 < count <= 100000 and len(raw) == end + 32 * count,
        "missing or extra endpoints",
    )
    totals = [0] * 8
    for entry in e.OUT.iter_unpack(memoryview(raw)[:end]):
        require(entry[2] <= entry[3], "row support interval")
        for j, v in enumerate(entry):
            totals[j] += v
    netlo = nethi = dlo = dhi = 0
    for offset in range(end, len(raw), 32):
        l = int.from_bytes(raw[offset : offset + 16], "little", signed=True)
        h = int.from_bytes(raw[offset + 16 : offset + 32], "little", signed=True)
        a, b = abs_box(l, h)
        netlo += l
        nethi += h
        dlo += a
        dhi += b
    require([netlo, nethi] == totals[:2] and dlo <= totals[3], "inconsistent aggregate")
    upper = totals[3]
    totals[2:4] = [dlo, dhi]
    return totals, upper


def check_reference(row, scores):
    ratio = audit.SCALE // e.STEP
    require(ratio * e.STEP == audit.SCALE, "different units")
    one, two = scores
    left, right = one[0] - two[1], one[1] - two[0]
    require(
        (left > 0 and row[0] > 0 or right < 0 and row[1] < 0)
        and row[1] * ratio >= left
        and row[0] * ratio <= right,
        "different exact margin",
    )
    require(
        row[4] * ratio <= one[1]
        and row[6] * ratio <= two[1]
        and row[2] * ratio <= one[1] + two[1],
        "nonphysical support",
    )


def tests(mode):
    doc = json.loads((HERE / (mode + "-response.json")).read_bytes())
    raw = gzip.decompress((HERE / (mode + "-bounds.bin.gz")).read_bytes())
    require(
        doc["plan"] == sha((HERE / "plan.md").read_bytes()) == e.PLAN
        and doc["revision"] == e.REV
        and doc["mode"] == mode
        and doc["physical"] is doc["approved"] is False
        and doc["decision"] == "HOLD"
        and doc["inputs"]["units_per_fF"] == e.STEP
        and sha(raw) == doc["digest"],
        "unknown stress record",
    )
    nominal, table, _, _ = audit.load(mode)
    uniform, summed_upper = distribution(raw, doc["inputs"]["keys"])
    counters = {p: Counter() for p in GRID}
    witnesses = {}
    status = bytearray()
    smallest = None
    for w, line in enumerate(table.splitlines()[1:]):
        item = line.split(b",")
        require(int(item[0]) == w and len(item) == 44, "word order")
        scores = [(int(item[j]), int(item[j + 1])) for j in (30, 42)]
        row = e.OUT.unpack_from(raw, w * e.OUT.size)
        check_reference(row, scores)
        point = classify(row, scores)
        for t, (joint, original, origin, extra) in point.items():
            acc = counters[t]
            acc[joint] += 1
            acc["independent_" + original] += 1
            acc["inherited"] += int(extra)
            acc["rescued"] += int(original != "stable" and joint == "stable")
            status.append({"open": 0, "stable": 1, "reversible": 2}[joint])
        verdict, _, rad, _ = point[10**7]
        if verdict == "reversible":
            witnesses.setdefault("reversible", [w, rad])
        if verdict == "stable":
            witnesses.setdefault("stable", [w, 10**7])
        if point[10**6][0] == "stable":
            witnesses.setdefault("stable_thousand", [w, 10**6])
        _, edge = audit.radius(*sorted(scores))
        if smallest is None or (edge, w) < smallest:
            smallest = (edge, w)
    require(w == 65535 and len(status) == 65536 * 8, "wrong population")
    witnesses["lowest_independent"] = [smallest[1], 10**7]
    for p, c in counters.items():
        require(
            c["independent_stable"] == nominal["strict_winners_at_ppb"][str(p)][0]
            and c["stable"] >= c["independent_stable"]
            and c["stable"] + c["reversible"] + c["open"] == 65536,
            "impossible census",
        )
        for k in (
            "stable",
            "reversible",
            "open",
            "independent_stable",
            "independent_reversible",
            "independent_open",
        ):
            c[k] += 0
    check_reference(uniform, nominal["sums"])
    view = classify(uniform, nominal["sums"])
    report = {
        "assignment": mode,
        "plan": e.PLAN,
        "revision": e.REV,
        "source": doc["digest"],
        "physical": False,
        "approval": False,
        "decision": "HOLD",
        "model": "one fractional error per projected endpoint pair, shared across layouts",
        "n": 65536,
        "ppb_grid": list(GRID),
        "counts": {str(k): dict(v) for k, v in counters.items()},
        "status_sha256": sha(status),
        "examples": witnesses,
        "forecasts": {
            "strict_over_90_at_thousand": counters[10**6]["stable"] * 10 > 9 * 65536,
            "some_reversal_at_percent": counters[10**7]["reversible"] > 0,
        },
        "uniform": {
            "winner": e.SIDES[int(uniform[0] > 0)],
            "row": uniform,
            "summed_word_support_hi": summed_upper,
            "outcomes": {
                str(t): {"shared": v[0], "independent": v[1], "adversarial_ppb": v[2]}
                for t, v in view.items()
            },
        },
    }
    return report, status


def run(mode, save):
    report, states = tests(mode)
    path = HERE / (mode + "-report.json")
    table = HERE / (mode + "-status.bin.gz")
    if save:
        require(not path.exists() and not table.exists(), "already recorded")
        with path.open("x") as w:
            w.write(json.dumps(report, sort_keys=True, indent=2) + "\n")
        with table.open("xb") as w:
            w.write(gzip.compress(states, compresslevel=5, mtime=0))
    require(
        json.loads(path.read_bytes()) == report
        and gzip.decompress(table.read_bytes()) == states,
        "decision drift",
    )
    print(mode, report["forecasts"], report["examples"], flush=True)
    for k in GRID[-3:]:
        row = report["counts"][str(k)]
        print(
            k,
            row["stable"],
            row["reversible"],
            row["open"],
            "uniform",
            report["uniform"]["outcomes"][str(k)]["shared"],
            flush=True,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=e.MODES)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    for k in (args.mode,) if args.mode else e.MODES:
        run(k, args.record)
