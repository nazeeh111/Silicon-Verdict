"""Audit all matched-input rows from the original support and timing tables.

Run directly with python3 -IB. No imports from the synthesis or scoring code.
Each test operand pair is added twice. Low residues from the results identify
the endpoint directions to look up in the original timing records.
"""

import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / "records"
MANIFESTS = {
    "carrytile": "96e70a1afdf1d97fa166e21f7c512c77cda027051b75817f0d1c6339a74824c1",
    "carryrace": "d2c3c7ff2e227ec48b773a064a0ac36547ae9d05adbc724163489eb6ee059189",
    "carrybase": "527fae641509e816fb306df7bfce4e44a98bf440b87603705b3424b11900cb50",
}
ORIENTATIONS = {
    "carrytile": ("default", "neural"),
    "carryrace": ("neural", "skip8"),
    "carrybase": ("default", "skip8"),
}
WEIGHT = 2**65
WORDS = (0, 1, 0xFFFFFFFF, 0x35AC9E71, 0x80000000)


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(x):
    return hashlib.sha256(x).hexdigest()


def traces(group, mode, c):
    folder = ROOT / "pins" / group
    mf = json.loads((folder / "manifest.json").read_bytes())["manifest"]
    check(
        sha((json.dumps(mf, sort_keys=True, indent=2) + "\n").encode())
        == MANIFESTS[group],
        "job",
    )
    name = f"{mode}-{c}-support.json"
    raw = gzip.decompress((folder / (name + ".gz")).read_bytes())
    check(
        sha(raw) == mf["files"]["audit/carryline-reports/" + name], "protected report"
    )
    return json.loads(raw)["signs"]


def add(a, q, initial, bits=32):
    x = a + q + initial
    y = a + q + 1 - initial
    return {(j, (x >> j) & 1) for j in range(bits) if (x ^ y) & (1 << j)}


def inputs(k, carry):
    """Test different values of all shared operands and unconstrained high bits."""
    variants = set()
    for a in WORDS:
        for high in WORDS:
            q = a ^ ((1 << k) - 1) ^ ((high << (k + 1)) & 0xFFFFFFFF)
            variants.add(tuple(sorted(add(a, q, carry))))
    check(len(variants) == 1, "inconsistent launch class")
    return dict(variants.pop())


def decision(a, b):
    if a is None or b is None:
        return "incomplete"
    if abs(a) <= 50000 or abs(b) <= 50000:
        return "unresolved"
    if a * b > 0:
        return "first_both" if a < 0 else "second_both"
    return "second_then_first" if a > 0 else "first_then_second"


def recalculate(rows, methods, initial, eligible, strict):
    paths = {m: {} for m in methods}
    data = rows[("rise", "fall")[initial]]
    for r, s in zip(data["timing"]["rows"], data["support"]["rows"], strict=True):
        j = r["bit"]
        stable = int(s["paired"][1])
        check(
            stable in (0, 1 << (63 - j))
            and s["equal"] is True
            and int(s["bypass"][1]) == 2**64,
            "class assumption",
        )
        if eligible.get(j) == r["end"] and (not strict or stable):
            paths[r["method"]][j] = r["arithmetic_fs"]
    winners = []
    for method in methods:
        d = paths[method]
        top = max(d.values(), default=None)
        winners.append((top, sorted(k for k in d if d[k] == top)))
    return winners


def one(result, banks, orientation, strict, schedules):
    counts = Counter()
    weights = Counter()
    peaks = [
        max(
            r["arithmetic_fs"]
            for section in src.values()
            for r in section["timing"]["rows"]
            if r["method"] == name
        )
        for src in banks
        for name in orientation
    ]
    check(peaks == [a["score_fs"] for a in result["peaks"]], "original maxima")
    score = result["strict" if strict else "cofactor"]
    check(
        score["indeterminate"] is False and len(score["classes"]) == 66,
        "conditioned records",
    )
    joint = {"primary": [], "exchange": [], "joint": []}
    complete = []
    seen = set()
    for item in score["classes"]:
        carry, k, n, label, p, e, penalty, losses, which = item
        check((carry, k) in schedules and (carry, k) not in seen, "coverage")
        seen.add((carry, k))
        options = []
        for schema in banks:
            options.extend(
                recalculate(schema, orientation, carry, schedules[carry, k], strict)
            )
        values, indices = zip(*options, strict=True)
        check(list(indices) == which, "endpoint identity")
        calculated = [
            a - b if a is not None and b is not None else None
            for a, b in (values[:2], values[2:])
        ]
        check(
            [p, e] == calculated and label == decision(*calculated),
            "changed comparison",
        )
        error = [
            u - v if v is not None else None for u, v in zip(peaks, values, strict=True)
        ]
        check(
            losses == error and penalty == (None if None in error else max(error)),
            "projection",
        )
        if penalty is not None:
            complete.append((penalty, carry, k))
        for name, gaps in zip(joint, (error[:2], error[2:], error), strict=True):
            if not any(v != 0 for v in gaps):
                joint[name].append([carry, k])
        check(n == 2**32 * (1 if k == 32 else 1 << (31 - k)), "residue multiplicity")
        counts[label] += 1
        weights[label] += n
    check(
        sum(weights.values()) == WEIGHT
        and dict(counts) == score["counts"]
        and dict(weights) == score["words"],
        "distribution",
    )
    check(
        all(score["maxima"][k]["classes"] == v for k, v in joint.items()),
        "simultaneous peaks",
    )
    if complete:
        low, c, k = min(complete)
        check(
            {"carry": c, "ones": k, "max_loss_fs": low} == score["closest"]
            and max(complete)[0] == score["largest_shortfall_fs"],
            "minimax",
        )
    else:
        check(
            score["closest"] is score["largest_shortfall_fs"] is None, "no full input"
        )
    return sum(counts[k] for k in ("first_then_second", "second_then_first")), int(
        bool(joint["joint"])
    )


def audit(doc):
    classes = {(c, k): inputs(k, c) for c in (0, 1) for k in range(33)}
    totals = {}
    for group, methods in ORIENTATIONS.items():
        for c in ("ff", "tt", "ss"):
            banks = [
                traces(group, m, c)
                for m in (group, group.replace("carry", "carryflip"))
            ]
            result = doc["results"][group][c]
            check(tuple(result["methods"]) == methods, "order")
            for strict, name in ((True, "strict"), (False, "cofactor")):
                changed, shared = one(result, banks, methods, strict, classes)
                total = totals.setdefault(name, [0, 0])
                total[0] += changed
                total[1] += shared
    for k, (changed, shared) in totals.items():
        check(
            doc["summary"][k + "_reversal_classes"] == changed
            and doc["summary"][k + "_joint"] == shared,
            "totals",
        )
    print("Verified 1,188 comparisons and both weightings", totals)


if __name__ == "__main__":
    audit(json.loads(gzip.decompress((ROOT / "common-input.json.gz").read_bytes())))
