"""Offline audit of signed wire loads using only Python's standard library.

Exact endpoints are re-read independently of the report generator. Magnitude
thresholds are descriptive and were added after seeing the sign census.
"""

import argparse
import csv
import gzip
import io
import json
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "manufacturing" / "loading"
MODES = (
    "carrytile",
    "carryfliptile",
    "carryrace",
    "carryfliprace",
    "carrybase",
    "carryflipbase",
)
LABELS = ("manual", "strict")
SCALE = 10**9
THRESHOLDS = ("0", "0.00001", "0.0001", "0.001", "0.01", "0.1")
RECEIPTS = "e724b8d056fe4b998d7e394ce9f1b7762cf6fa0eded3cea0f3525d3f1485d045"
REPORT = "2aaf935839b420d4a637fd9bc190aa829ff801468585bad90080e90a5f70f459"


def require(test, why):
    if not test:
        raise ValueError(why)


def verify(blob, pin):
    require(sha256(blob).hexdigest() == pin, "unrecognized file")
    return blob


def column(row, bounds):
    a, b = Fraction(row["bare"]), Fraction(row["filler"])
    require(
        min(a, b) >= 0 and b - a == Fraction(row["difference"]), "inconsistent load"
    )

    def ends(k):
        lo, hi = (int(bounds[k + "_" + s]) for s in ("lo", "hi"))
        require(lo <= (a if k == "bare" else b) <= hi, "load outside enclosure")
        return lo, hi

    x, y = ends("bare")
    u, v = ends("filler")
    lower = u - y
    upper = v - x
    require(
        lower == int(bounds["filler_change_lo"])
        and upper == int(bounds["filler_change_hi"]),
        "invalid difference bounds",
    )
    return a, b - a, min(abs(lower), abs(upper)) if upper < 0 or lower > 0 else 0


def load(root, label):
    folder = root / "carry" / label
    receipt = json.loads((folder / "receipt.json").read_bytes())
    hashes = receipt["manifest"]["files"]

    def read(name):
        z = name.endswith(".csv")
        b = (folder / (name + ".gz" if z else name)).read_bytes()
        return verify(
            gzip.decompress(b) if z else b,
            hashes["audit/carryline-reports/" + label + "/" + name],
        )

    summary = json.loads(read("summary.json"))
    require(
        summary["mode"] == label
        and summary["physical"] is summary["approved"] is False
        and summary["paths"] == 960
        and summary["units"] == "1e-24 F",
        "unexpected summary",
    )
    csvs = [
        csv.DictReader(io.StringIO(read(t).decode()))
        for t in ("exact.csv", "signals.csv")
    ]
    columns = {}
    seen = set()
    for row, bounds in zip(*csvs, strict=True):
        key = row["net"]
        require(
            key == bounds["signal"]
            and key not in seen
            and row["data"] == bounds["data"]
            and row["data"] in ("0", "1"),
            "different signal",
        )
        seen.add(key)
        a, change, cert = column(row, bounds)
        if row["data"] == "1":
            columns[key] = (bounds["spice_node"], a, change, cert)
    require(len(seen) == summary["nets"], "incomplete table")
    return columns, summary["terminals"]


def pair(left, right):
    require(left.keys() == right.keys(), "incomplete wire set")
    entries = {}
    for key, (terminal, a, x, m) in left.items():
        target, b, y, n = right[key]
        require((terminal, a) == (target, b), "different physical coordinate")
        entries[key] = (x, y, min(m, n))
    return entries


def recount(rows, baseline):
    matrix = [[0] * 3 for _ in range(3)]
    floor = []
    guaranteed = []
    zeros = 0
    for x, y, margin in rows.values():
        matrix[1 + (x > 0) - (x < 0)][1 + (y > 0) - (y < 0)] += 1
        zeros += (x == 0) != (y == 0)
        if x * y < 0:
            value = min(abs(x), abs(y))
            require(0 <= margin <= value, "invalid joint enclosure")
            floor.append(value)
            guaranteed.append(margin)
    require(
        matrix == baseline["manual_by_strict"]
        and len(rows) == baseline["count"]
        and zeros == baseline["zero_change"]
        and len(floor) == baseline["opposite"]
        and sum(x > 0 for x in guaranteed) == baseline["opposite_certified"],
        "changed sign census",
    )
    counts = []
    for q in THRESHOLDS:
        threshold = Fraction(q) * SCALE
        counts.append(
            [
                sum(x >= threshold for x in floor),
                sum(x > 0 and x >= threshold for x in guaranteed),
            ]
        )
    return {
        "count": len(rows),
        "opposite": len(floor),
        "counts": counts,
        "median_min_fF": str(median(floor) / SCALE) if floor else None,
        "max_min_fF": str(max(floor) / SCALE) if floor else None,
    }


def recover(root=ROOT):
    labels = sorted(k + "-" + m for m in MODES for k in LABELS)
    verify(
        b"".join((root / "carry" / k / "receipt.json").read_bytes() for k in labels),
        RECEIPTS,
    )
    report = json.loads(verify((root / "tile-comparison.json").read_bytes(), REPORT))
    require(
        report["sign_order"] == ["lower", "equal", "higher"]
        and report["proposal_order"] == list(LABELS)
        and report["physical"] is report["approved"] is False,
        "misclassified comparison",
    )
    pooled = {}
    placements = {}
    for m in MODES:
        (one, p), (two, t) = [load(root, k + "-" + m) for k in LABELS]
        expected = report["layouts"][m]
        require(p == t and p["identity"] == expected["identity"], "graph change")
        values = pair(one, two)
        entry = recount(values, expected["populations"]["data"])
        entry["inputs"] = {}
        for q, paths in p["examples"].items():
            a = set(paths["default"]["nets"])
            b = set(paths["neural"]["nets"])
            pop = expected["examples"][q]["populations"]
            parts = {
                "union": a | b,
                "shared": a & b,
                "direct_only": a - b,
                "neural_only": b - a,
            }
            entry["inputs"][q] = {
                k: recount({n: values[n] for n in keys}, pop[k])
                for k, keys in parts.items()
            }
        placements[m] = entry
        pooled.update({(m, n): v for n, v in values.items()})
    return {
        "physical": False,
        "thresholds_fF": list(THRESHOLDS),
        "columns": ["exact", "independent_enclosures"],
        "layouts": placements,
        "all": recount(pooled, report["pooled"]["data"]),
        "excluding_reduced_margin": recount(
            {k: v for k, v in pooled.items() if k[0] != "carryflipbase"},
            report["excluding_carryflipbase"],
        ),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--json", action="store_true")
    opt = cli.parse_args()
    result = recover()
    if opt.json:
        print(json.dumps(result, sort_keys=True, indent=2))
    else:
        print("Modeled data wires", result["all"]["count"])
        print("Minimum change on both sides (fF)   Exact   Enclosure")
        for val, (exact, band) in zip(THRESHOLDS, result["all"]["counts"], strict=True):
            print(f"{val:>33} {exact:>7} {band:>11}")
        print("No manufactured observations")
