"""Separate calibration error from scoring error for the frozen four-reading policies.

A single signed coordinate suffices for the relative gain in one stage once
the other nine pairs are proved irrelevant. The signed gains may differ
between stages. Each nonempty calibration interval has one scoring root.
"""

import argparse
import json
from fractions import Fraction as Q
from hashlib import sha256
from itertools import pairwise

from . import gain as g

PATH = g.DIR / "frontier.json"
UNIT = 10**12
RADIUS = UNIT // 500
PIN = "14a73c44720e9fb1b812d5e472ba77841a88e213"


def score_factor(tick):
    return g.multiplier(Q(tick, UNIT))


def total(ratios, z):
    return sum((g.g(v * z) for v in ratios), start=Q(0))


def scoring_root(ratios):
    """Isolate the unique positive zero in between consecutive target ties.

    In this interval z * sum(g(r z)) = A z^2 + B z - C. The signs on
    either side of the root require no approximation to a square root.
    """
    ties = sorted({1 / r for r in ratios})
    left, right = 0, len(ties) - 1
    g.check(
        total(ratios, ties[left]) < 0 < total(ratios, ties[right]),
        "coincident target ratios",
    )
    while right - left > 1:
        mid = (left + right) // 2
        value = total(ratios, ties[mid])
        g.check(value != 0, "a target tie is also a score zero")
        if value < 0:
            left = mid
        else:
            right = mid
    v, w = ties[left], ties[right]
    high = [r for r in ratios if r * v >= 1]
    low = [r for r in ratios if r * w <= 1]
    g.check(len(low) + len(high) == len(ratios), "unpartitioned scoring term")
    a = sum(high, Q())
    b = len(low) - len(high)
    c = sum((1 / r for r in low), Q())

    def poly(z):
        return (a * z + b) * z - c

    g.check(poly(v) < 0 < poly(w), "no positive root")
    lo, hi = -UNIT // 2, UNIT // 2
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if poly(score_factor(mid)) < 0:
            lo = mid
        else:
            hi = mid
    x, y = score_factor(lo), score_factor(hi)
    g.check(v < x < y < w and poly(x) < 0 < poly(y), "root enclosure")
    return {
        "signed_score_gain": [lo, hi],
        "score_factor_cell": [str(v), str(w)],
        "above_below": [len(high), len(low)],
        "A_B_C": [str(a), b, str(c)],
    }


def certificate():
    prior = (g.DIR / "reissue.json").read_bytes()
    g.check(
        prior
        == (json.dumps(g.certificate(), indent=2, sort_keys=True) + "\n").encode(
            "ascii"
        ),
        "earlier gain check",
    )
    previous = json.loads(prior)["reissue"]
    edges = [
        score_factor(-RADIUS),
        *(Q(k["factor"]) for k in previous["crossings"]),
        score_factor(RADIUS),
    ]
    index = [k["index"] for k in previous["crossings"]] + [None]
    result = []
    for (a, b), gate in zip(pairwise(edges), index, strict=True):
        active = g.terms(b)[0]
        g.check(active == g.terms(a, right_limit=True)[0], "interval changed")
        polarity = {s for s, r in active.values()}
        g.check(len(polarity) <= 1, "multiple disagreement directions")
        r = [v for s, v in active.values()]
        d = next(iter(polarity), 0)

        def value(t, r=r, direction=d):
            return g.bound(direction * total(r, score_factor(t)) / 2040)

        result.append(
            {
                "through_tie": gate,
                "count": len(active),
                "sign": d,
                "scores": [value(t) for t in (-RADIUS, 0, RADIUS)],
                "root": scoring_root(r) if r else None,
            }
        )
    g.check([c["count"] for c in result] == [0, 14, 16, 35], "calibration regimes")
    g.check(
        all(c["root"]["signed_score_gain"][1] < -RADIUS for c in result[1:3]),
        "earlier root inside box",
    )
    g.check(
        0
        < result[3]["root"]["signed_score_gain"][0]
        < result[3]["root"]["signed_score_gain"][1]
        < RADIUS,
        "last root",
    )
    return {
        "source": PIN,
        "gain_certificate_sha256": sha256(prior).hexdigest(),
        "evidence": "external historical data, post hoc stress test",
        "fabrication_approval": False,
        "project_measurements": 0,
        "scale": UNIT,
        "radius_each_stage": RADIUS,
        "cells": result,
        "decision_strictly_better_in_box": {
            "condition": "both strictly greater",
            "calibration_threshold": previous["crossings"][-1]["signed_gain"],
            "score_threshold": result[-1]["root"]["signed_score_gain"],
        },
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--save", action="store_true", help="create a missing certificate")
    obj = certificate()
    payload = (json.dumps(obj, sort_keys=True, indent=2) + "\n").encode("ascii")
    if cli.parse_args().save:
        with PATH.open("xb") as fd:
            fd.write(payload)
    g.check(PATH.read_bytes() == payload, "frontier changed")
    print("Separate stage errors verified.", obj["decision_strictly_better_in_box"])
    print("Units 1e-12. Post hoc on historical data only.")
