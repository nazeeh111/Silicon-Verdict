"""Integer decisions for the external temperature experiment. No physical DUT data."""

import hashlib
import math
from collections import Counter
from fractions import Fraction

from manufacturing.records import digest, formatted, require

from . import source as src

FRAME = "d3e9484b1200470f359221cd16369b7af4accad06bbb1aff5f3f1f2355848469"
PLAN = "b88efc5297a915e3a996b3ed874a066f70052faa25c472c6cfabb20f23705d21"
READER = "c333917df516ee69c35fb2367dfb11130b83e46a35afe6dce0566007e6b22694"
WIDTHS = dict(zip(src.NAMES, (1600, 1600, 1696, 1696)))
TEMPERATURES = (5, 15, 25, 35, 45, 55)
TARGETS = (55, 5, 15, 35, 45)
PRIMARY = 55
LOCAL = 25
HIGH = 45
N = 25
SCALE = 10**9
MAXIMUM = 2**32 - 1
LCM = math.lcm(*(w // 4 for w in WIDTHS.values()))
METHODS = ("always_a", "local", "donor", "scaled")
SEED = "sv-temperature-v1"


def sha(key):
    return hashlib.sha256((SEED + "/" + key).encode("ascii")).digest()


def order(labels):
    """Use the same split even if different files list boards in different orders."""
    require(len(labels) == 2 * N and len(set(labels)) == len(labels), "board roster")
    ordered = sorted(labels, key=lambda x: (sha("board/" + str(x)), x))
    return [labels.index(k) for k in ordered]


def quartets(name):
    ids = sorted(range(WIDTHS[name]), key=lambda j: (sha(name + "/" + str(j)), j))
    return list(zip(*[iter(ids)] * 4, strict=True))


def bounds():
    return {
        "source": src.LOCK,
        "axes": FRAME,
        "plan": PLAN,
        "reader": READER,
        "grouping": digest(formatted({k: quartets(k) for k in WIDTHS})),
        "sensors_per_file": WIDTHS,
        "unused_sensors": {k: v % 4 for k, v in WIDTHS.items()},
        "quartets_per_board": sum(WIDTHS.values()) // 4,
        "donors": N,
        "receivers": N,
        "number_per_target": N * sum(WIDTHS.values()) // 4,
        "targets_c": list(TARGETS),
        "primary_c": PRIMARY,
        "calibration_c": LOCAL,
        "unavailable_at_issue_c": list(TARGETS),
        "evidence": "external_fpga_thermal",
        "silicon_verdict_devices": 0,
        "approved": False,
    }


def medians(values, stats):
    """The selected rank is 51 of 101. A full sort is a separate rank check."""
    import numpy as np

    require(values.dtype == np.uint32 and values.shape[1:] == (101,), "count format")
    middle = np.partition(values, 50, axis=1)[:, 50]
    require(np.array_equal(middle, np.sort(values, axis=1)[:, 50]), "rank mismatch")
    stats["read"] += int(values.size)
    stats["zero"] += int((values == 0).sum())
    stats["uint32_max"] += int((values == MAXIMUM).sum())
    stats["zero_median"] += int((middle == 0).sum())
    stats["uint32_max_median"] += int((middle == MAXIMUM).sum())
    return middle.tolist()


def train(x, y):
    """Find the 13th of 25 ratios by sorting, and check its rank by cross-products."""
    require(len(x) == len(y) == N, "donor roster")
    typical, adjustment = [], []
    for xs, ys in zip(zip(*x, strict=True), zip(*y, strict=True), strict=True):
        mid = sorted(ys)[N // 2]
        ratio = sorted(Fraction(b, a) for a, b in zip(xs, ys))[N // 2]
        comparisons = [
            b * ratio.denominator - a * ratio.numerator for a, b in zip(xs, ys)
        ]
        require(
            sum(c <= 0 for c in comparisons) > N // 2
            and sum(c >= 0 for c in comparisons) > N // 2
            and sum(v <= mid for v in ys) > N // 2
            and sum(v >= mid for v in ys) > N // 2,
            "wrong donor rank",
        )
        typical.append(mid)
        adjustment.append(ratio)
    return typical, adjustment


def compare(a, b):
    """Positive means preference for B. Exact equality is a forecast tie."""
    return int(b > a) - int(a > b)


def slower(x, g):
    i, j, k, l = g
    return min(x[i], x[j]), min(x[k], x[l])


def scaled_order(x, r, group):
    a, b = slower([x[j] * r[j] for j in group], range(4))
    # Independent evaluation uses undivided integer products and no Fraction ordering.
    u, v, w, z = ((x[j] * r[j].numerator, r[j].denominator) for j in group)
    left = u if u[0] * v[1] <= v[0] * u[1] else v
    right = w if w[0] * z[1] <= z[0] * w[1] else z
    sign = compare(a, b)
    require(
        sign == compare(left[0] * right[1], right[0] * left[1]), "forecast mismatch"
    )
    return sign


def predict(name, local, donor, ratios):
    values = []
    for g in quartets(name):
        values.append(
            (
                -1,
                compare(*slower(local, g)),
                compare(*slower(donor, g)),
                scaled_order(local, ratios, g),
            )
        )
    return values


def quality():
    return Counter(
        dict.fromkeys(
            ("read", "zero", "uint32_max", "zero_median", "uint32_max_median"), 0
        )
    )


def valid(q):
    return q["zero_median"] == q["uint32_max_median"] == 0


def observe(signs, a, b):
    """One old-vs-new choice in integer units of 1e-9 percentage point."""
    require(
        0 < a < MAXIMUM and 0 < b < MAXIMUM and all(s in (-1, 0, 1) for s in signs),
        "invalid scores",
    )
    truth = compare(a, b)
    baseline = signs[1]
    loss = (100 * SCALE * abs(b - a)) // min(a, b)
    wrong = [(s > 0) != (truth > 0) and truth != 0 for s in signs]
    return [
        (
            loss if wrong[k] else 0,
            int(wrong[k]),
            int(s == 0),
            int(truth * s != 0),
            int(truth * s < 0),
            int((s > 0) != (baseline > 0)),
            int(wrong[1] and not wrong[k]),
            int(wrong[k] and not wrong[1]),
        )
        for k, s in enumerate(signs)
    ]
