"""Compare coarse and detailed slacks using the precision of the printed numbers."""

import argparse
import json
from collections import Counter
from decimal import ROUND_HALF_EVEN, Context, Decimal

from asic.recurrence import archives
from manufacturing.records import formatted, require

from . import audit, compare, probe, run, study


def cell(value, precision):
    """Outward closed rounding cell, including unequal steps across a power of ten."""
    ctx = Context(prec=precision, rounding=ROUND_HALF_EVEN)
    require(
        value.is_finite() and value > 0 and len(value.as_tuple().digits) == precision,
        "unexpected precision or sign",
    )
    return (value.next_minus(ctx) + value) / 2, (value.next_plus(ctx) + value) / 2


def rounding(coarse, fine):
    a, b = cell(coarse, 4)
    x, y = cell(fine, 9)
    common = not (b < x or y < a)
    rounded = Context(prec=4, rounding=ROUND_HALF_EVEN).plus(fine)
    return common, rounded == coarse


def table(blob):
    raw = run.unpack(json.loads(blob))
    result = {}
    for k in compare.PATHS:
        checks = json.loads(raw[k], parse_float=Decimal)["checks"]
        require(len(checks) == 400, "partial report")
        for row in checks:
            identity = (k, row["endpoint"])
            require(identity not in result, "repeated register")
            result[identity] = (
                row["slack"],
                tuple(q["pin"] for q in row["source_path"]),
            )
    return result


def load(fetch):
    _, first = archives.read(
        audit.STAGE, audit.NAMES, prefix=audit.PREFIX, root=audit.BASE / "initial"
    )
    info, later = archives.read(
        probe.STAGE, ["execution.json"], prefix=study.PREFIX, root=study.ROOT
    )
    audit.pin(first, audit.STAGE, audit.RECORD, [audit.PREFIX])
    study.pin(later, info["execution.json"])
    return archives.raw(first, audit.STAGE, fetch), archives.raw(
        later, probe.STAGE, fetch
    )


def assess(fetch):
    low, high = load(fetch)
    data = {}
    for c in study.intervals.CORNERS:
        for name, old in (("nominal", "archive"), ("default", "bare")):
            path = "-" + c + ".json"
            coarse = table(low[audit.PREFIX + old + path])
            detailed = table(high[study.PREFIX + name + path])
            require(coarse.keys() == detailed.keys(), "mismatched registers")
            for key, (s, pins) in coarse.items():
                t, other = detailed[key]
                agree, exact = rounding(s, t)
                data.setdefault((c, *key), {})[name] = (
                    s,
                    t,
                    pins == other,
                    agree,
                    exact,
                )
    counts = Counter()
    mismatch = []
    changes = []
    for key in sorted(data):
        row = data[key]
        x, y = row["nominal"], row["default"]
        for name, (s, t, pins, common, nearest) in row.items():
            counts["comparisons"] += 1
            counts["same_pins"] += pins
            counts["rounding_compatible"] += common
            counts["same_after_rounding"] += nearest
            if not common or not nearest or not pins:
                mismatch.append(
                    {
                        "id": [*key, name],
                        "coarse": str(s),
                        "detailed": str(t),
                        "compatible": common,
                        "pin_match": pins,
                    }
                )
        dl, dh = [(y[i] - x[i]) * 10**12 for i in (0, 1)]
        counts["changed_both"] += bool(dl and dh)
        counts["changed_coarse_only"] += bool(dl and not dh)
        counts["changed_fine_only"] += bool(dh and not dl)
        counts["matched_both"] += not dl and not dh
        counts["opposite_signs"] += dl * dh < 0
        changes.append((abs(dl), abs(dh), key))
    counts["endpoints"] = len(changes)
    require(
        counts["endpoints"] == 4800 and counts["comparisons"] == 9600, "wrong scope"
    )
    top = max(v[0] for v in changes)
    worst = [v for v in changes if v[0] == top]
    return {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "counts": dict(counts),
        "mismatches": mismatch,
        "largest_coarse_ps": str(top.normalize()),
        "among_largest": {
            "n": len(worst),
            "min_fine_ps": str(min(v[1] for v in worst).normalize()),
            "max_fine_ps": str(max(v[1] for v in worst).normalize()),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--write", action="store_true")
    options = parser.parse_args()
    result = assess(options.fetch)
    target = study.ROOT / "rounding.json"
    if options.write:
        with target.open("xb") as stream:
            stream.write(formatted(result))
    require(target.read_bytes() == formatted(result), "different rounding analysis")
    print(result["counts"], result["among_largest"], "HOLD")
