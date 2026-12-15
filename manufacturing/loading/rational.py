"""Post hoc cross-check using exact star-mesh elimination on the two small networks.

Input values are the printed capacitances, in 10^-24 F. Eliminate every
capacitor-only node and retain each diagonal on the prescribed terminals.
No iterative solver, residual tolerance or floating-point operation enters.
"""

import argparse
import csv
import gzip
import io
import json
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from pathlib import Path

DEST = Path(__file__).resolve().parent / "records"
PINS = {
    "swapped": "d445ac0149576ab2fa03e236b76238eeaa87876326d01a9c92c204d1d3f4d4c4",
    "mixed": "6a08d998518e00071913ab4a891aec424e9019039c2d31960bfbd1e5790b8339",
}


def require(condition, why):
    if not condition:
        raise ValueError(why)


def formatted(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def membership(paths):
    out = defaultdict(set)
    for row in paths:
        if row["status"] == "resolved":
            block = "target" if row["trial"] == "target" else "draws"
            for feature in ("data", "clocks"):
                out[block + "_" + feature].update(row[feature])
    return out


def reduce_network(model):
    """Eliminate floating vertices. Other prescribed voltages stay at zero."""
    diagonal = list(map(Fraction, model["diagonal"]))
    inside = [{} for _ in diagonal]
    border = [{} for _ in diagonal]
    for a, b, v in model["mutual"]:
        require(a < b and b not in inside[a] and v > 0, "invalid mutual capacitance")
        inside[a][b] = inside[b][a] = Fraction(v)
    base = {}
    for name, (total, links) in model["sources"].items():
        require(total >= sum(value for _, value in links), "source diagonal")
        base[name] = Fraction(total)
        for j, value in links:
            require(name not in border[j] and value > 0, "invalid boundary")
            border[j][name] = Fraction(value)
    for j, d in enumerate(diagonal):
        require(
            d >= sum(inside[j].values()) + sum(border[j].values()), "negative remainder"
        )
    for k, d in enumerate(diagonal):
        # d is the updated diagonal as of this step. Ungrounded islands
        # end in a zero pivot with no remaining connections.
        require(d >= 0, "negative pivot")
        if not d:
            require(not inside[k] and not border[k], "singular connected pivot")
            continue
        for name, c in border[k].items():
            base[name] -= c * c / d
        for a, v in inside[k].items():
            require(a > k and inside[a].pop(k) == v, "elimination order")
            diagonal[a] -= v * v / d
            for name, c in border[k].items():
                border[a][name] = border[a].get(name, 0) + c * v / d
        for (a, v), (b, w) in combinations(inside[k].items(), 2):
            inside[a][b] = inside[b][a] = inside[a].get(b, 0) + v * w / d
    return base


def sign(x):
    return "lower" if x < 0 else "higher" if x > 0 else "equal"


def check(row, key, value):
    for lo, hi in (("lo", "hi"), ("flux_lo", "flux_hi"), ("cut", "grounded")):
        require(
            int(row[key + "_" + lo]) <= value <= int(row[key + "_" + hi]),
            "failed independent enclosure",
        )


def evaluate(mode):
    data = gzip.decompress((DEST / (mode + ".json.gz")).read_bytes())
    require(sha256(data).hexdigest() == PINS[mode], "different input")
    cert = json.loads(data)
    cases = ("bare", "filler")
    rows = {}
    for key in cases:
        rows[key] = reduce_network(cert["networks"][key]["model"])
    with (DEST / (mode + "-signals.csv")).open(newline="") as f:
        measured = list(csv.DictReader(f))
    names = sorted(rows["bare"])
    require(
        names == [x["signal"] for x in measured] == sorted(rows["filler"]),
        "missing net",
    )
    groups = membership(cert["paths"])
    records = defaultdict(dict)
    raw = io.StringIO()
    w = csv.writer(raw, lineterminator="\n")
    w.writerow(
        [
            "signal",
            "bare_fraction",
            "filler_fraction",
            "change_fraction",
            "sign",
            "original",
        ]
    )
    for row in measured:
        name = row["signal"]
        require(row["spice_node"] == cert["extracted"]["nets"][name], "different node")
        require(
            all(row[k] == str(int(name in values)) for k, values in groups.items()),
            "population",
        )
        for key in cases:
            total, links = cert["networks"][key]["model"]["sources"][name]
            require(
                int(row[key + "_grounded"]) == total
                and int(row[key + "_cut"]) == total - sum(v for _, v in links),
                "source sums",
            )
            check(row, key, rows[key][name])
        u, v = (rows[k][name] for k in cases)
        change = v - u
        a, b = (int(row["filler_change_" + n]) for n in ("lo", "hi"))
        require(a <= change <= b, "difference")
        before = sign(a) if sign(a) == sign(b) else "open"
        after = sign(change)
        require(before == "open" or before == after, "disjoint answers")
        w.writerow([name, u, v, change, after, before])
        for group, signals in groups.items():
            if name not in signals:
                continue
            item = {"sign": after, "original": before, "abs": abs(change)}
            for k in ("cut", "grounded"):
                item[k] = sign(int(row["filler_" + k]) - int(row["bare_" + k]))
            records[group][name] = item
    stats = {}
    for group, table in records.items():
        counter = Counter(v["sign"] for v in table.values())
        exceptions = {
            key: {
                k: t["sign"]
                for k, t in table.items()
                if t[key] != t["sign"] and t["sign"] != "equal" and t[key] != "equal"
            }
            for key in ("cut", "grounded")
        }
        maximum = max(t["abs"] for t in table.values())
        stats[group] = {
            "count": len(table),
            "sign": dict(counter),
            "opposite": exceptions,
            "open_now_resolved": {
                k: v["sign"] for k, v in table.items() if v["original"] == "open"
            },
            "maximizers": [k for k, t in table.items() if t["abs"] == maximum],
            "maximum": str(maximum),
        }
    return {
        "layout": mode,
        "physical": False,
        "approved": False,
        "basis": "post_hoc_exact_printed_capacitances",
        "units": "1e-24 F",
        "signals": len(names),
        "groups": stats,
    }, raw.getvalue().encode()


def run(mode, record=False):
    result, data = evaluate(mode)
    for ext, value in (("json", formatted(result)), ("csv", data)):
        path = DEST / f"{mode}-exact.{ext}"
        if record:
            with path.open("xb") as f:
                f.write(value)
        require(path.read_bytes() == value, "different exact result")
    print("EXACT", mode, result["signals"], result["groups"]["target_data"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--layout", choices=PINS)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    for mode in (args.layout,) if args.layout else PINS:
        run(mode, args.record)
