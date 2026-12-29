"""Certify all equally good shared periods, including ties on disconnected sets.

Only the existing unfilled timing models are read. No clock is driven.
"""

import argparse
import json
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import pairwise, product
from pathlib import Path
from typing import NamedTuple

from asic.carrytile.bypass.design import write
from manufacturing.records import digest, formatted, require

from . import positions, replay
from . import schedule as s

STATIC = 25000
REQUEST = 25000
TICKS = 1000
WEIGHTS = ("uniform", "balanced")
BASE = s.ROOT / "results.json"
PINS = {
    "results.json": "75758a16194588aba19196de3f92cc081cbce8c187d609f43ef9aa3c0cca2525",
    "positions.json": "e442493d03272a3cc1349686e22cbade54889375ce84d35e66ec2ef700fd7c6c",
}


class Band(NamedTuple):
    lo_fs: int
    hi_fs: int
    mass: int
    k: int
    c: int
    bit: int

    @property
    def start(self):
        return -(-self.lo_fs // TICKS)

    @property
    def stop(self):
        return self.hi_fs // TICKS + 1

    def score(self, balanced):
        return self.mass << (min(32, self.k + 1) if balanced else 0)


def interval(pair, weight, example):
    # Keep both arms at once. Convert the strict endpoint to an inclusive
    # upper bound on the integer-femtosecond grid before finding the ticks.
    return Band(
        max(min(p) for p in pair) + STATIC + REQUEST,
        min(max(p) for p in pair) - STATIC - REQUEST - 1,
        weight,
        example["k"],
        example["c"],
        positions.minimum(example),
    )


def bands(cases, examples):
    return [interval(pair, w, e) for (pair, w), e in zip(cases, examples, strict=True)]


def exact_sweep(ranges):
    """Each record names one closed tick interval with a fixed set of hits."""
    events = defaultdict(list)
    for i, b in enumerate(ranges):
        if b.start < b.stop:
            events[b.start].append((True, i))
            events[b.stop].append((False, i))
    current = set()
    for start, stop in pairwise(sorted(events)):
        for add, i in events[start]:
            if add:
                current.add(i)
            else:
                current.remove(i)
        if current:
            yield start, stop - 1, [ranges[i] for i in sorted(current)]


def summary(ranges, balanced):
    denominator = 66 * (1 << 64) if balanced else s.TOTAL
    winners = []
    # A partial sweep can encounter a plateau that still extends past the
    # next event. Only a global maximum must be the full intersection.
    candidates = [
        (sum(r.score(balanced) for r in active), a, z, active)
        for a, z, active in exact_sweep(ranges)
    ]
    best = max((row[0] for row in candidates), default=0)
    for mass, a, z, active in candidates:
        if mass != best:
            continue
        left = max(r.lo_fs for r in active)
        right = min(r.hi_fs for r in active)
        require(
            (a - 1) * 1000 < left <= a * 1000 <= z * 1000 <= right < (z + 1) * 1000,
            "maximum not a full intersection",
        )
        mid = (left + right) // 2000

        def extra(t, left=left, right=right):
            return min(t * 1000 - left, right - t * 1000)

        possible = {a, z, mid, mid + 1}
        opt = max((extra(t), -t) for t in possible if a <= t <= z)
        classes = Counter()
        indices = Counter()
        for r in active:
            classes[f"{r.c}/{r.k}"] += r.score(balanced)
            indices[str(r.bit)] += r.score(balanced)
        winners.append(
            {
                "first_ps": a,
                "last_ps": z,
                "count": z - a + 1,
                "first_extra_fs": extra(a),
                "max_extra_fs": opt[0],
                "center_ps": -opt[1],
                "by_class": dict(classes),
                "by_minimum": dict(indices),
            }
        )
    # Zero mass means no usable setting. No confidence interval or hardware claim.
    center = max(((x["max_extra_fs"], -x["center_ps"]) for x in winners), default=None)
    return {
        "denominator": denominator,
        "maximum": best,
        "fraction": str(Fraction(best, denominator)),
        "ticks": sum(x["count"] for x in winners),
        "intervals": winners,
        "center_ps": None if center is None else -center[1],
        "max_extra_fs": None if center is None else center[0],
        "higher_target_ticks": sum(
            x["count"] for x in winners if set(x["by_minimum"]) != {"0"}
        ),
        "nonzero_length_ticks": sum(
            x["count"]
            for x in winners
            if any(int(k.split("/")[1]) > 0 for k in x["by_class"])
        ),
    }


def verify_dense(raw, answers):
    """Independent exhaustive tick census using the kit's arithmetic reader.

    Work from whole-period comparisons. Count each successful tick per
    component, without event coalescing or a formula for a midpoint.
    """
    markers = defaultdict(list)
    for i, r in enumerate(raw):
        count, visible, gaps, periods, bits, _, _, c, k, *_ = r
        if not (visible and gaps[0] * gaps[1] < 0 and min(map(abs, gaps)) > 50000):
            continue
        feasible = replay.feasible(r, 25000)
        if not feasible:
            continue
        (a, b), (u, v) = feasible
        for tick in range(max(a, u), min(b, v) + 1):
            extra = min(
                min(tick * 1000 - min(pair) - 50000, max(pair) - 50001 - tick * 1000)
                for pair in (periods[:2], periods[2:])
            )
            require(extra >= 0, "negative margin")
            markers[tick].append((count, c, k, min(bits), extra, i))
    for label, sol in answers.items():

        def mass(n, k, label=label):
            if label == "uniform":
                return n
            return (n * (1 << 64)) // (1 << (64 - min(k + 1, 32)))

        weights = {
            t: sum(mass(n, k) for n, _, k, *_ in rows) for t, rows in markers.items()
        }
        largest = max(weights.values(), default=0)
        ticks = {t for t, n in weights.items() if n == largest}
        require(
            largest == sol["maximum"] and len(ticks) == sol["ticks"], "optimum count"
        )
        remaining = set(ticks)
        optima = []
        for span in sol["intervals"]:
            first, last = span["first_ps"], span["last_ps"]
            opt = []
            index = None
            for t in range(first, last + 1):
                require(t in remaining, "missing or overlapping tick")
                remaining.remove(t)
                classes = Counter()
                positions_ = Counter()
                ids = set()
                for n, c, k, j, _, i in markers[t]:
                    weight = mass(n, k)
                    classes[f"{c}/{k}"] += weight
                    positions_[str(j)] += weight
                    ids.add(i)
                if index is None:
                    index = ids
                require(
                    ids == index
                    and dict(classes) == span["by_class"]
                    and dict(positions_) == span["by_minimum"],
                    "support changes",
                )
                opt.append((min(row[4] for row in markers[t]), -t))
            require(
                max(opt) == (span["max_extra_fs"], -span["center_ps"])
                and opt[0][0] == span["first_extra_fs"],
                "center",
            )
            optima.append(max(opt))
        require(not remaining, "missed optimal ticks")
        if optima:
            require(
                max(optima) == (sol["max_extra_fs"], -sol["center_ps"]), "best center"
            )
        else:
            require(sol["center_ps"] is sol["max_extra_fs"] is None, "empty center")


def study():
    for name, h in PINS.items():
        require(digest((s.ROOT / name).read_bytes()) == h, "unexpected study")
    source = json.loads(BASE.read_bytes())
    inputs = s.read()
    outcomes = {}
    for w, t, policy in product(s.WIDTHS, s.CORNERS, ("plain", "encode")):
        key = f"{w}/{t}/{policy}"
        _, cases, examples = s.count(w, t, policy, inputs)
        spans = bands(cases, examples)
        result = {name: summary(spans, name == "balanced") for name in WEIGHTS}
        verify_dense(replay.rows(inputs[0], w, t, policy), result)
        uniform = result["uniform"]
        base = source["panels"][key]["tolerances_fs"]["25000"]["common"]
        require(
            base["count"] == uniform["maximum"]
            and (
                base["requests_ps"] == [uniform["intervals"][0]["first_ps"]] * 2
                if base["count"]
                else not base["requests_ps"]
            ),
            "changed baseline",
        )
        outcomes[key] = result
        if policy == "encode":
            equal = result["balanced"]
            print(
                key,
                uniform["ticks"],
                uniform["center_ps"],
                uniform["max_extra_fs"],
                uniform["nonzero_length_ticks"],
                equal["ticks"],
                equal["nonzero_length_ticks"],
            )
    return {
        "schema": "sv-f-optimal-periods-1",
        "evidence": "model_on_extracted_static_timing",
        "decision": "HOLD",
        "measurements": 0,
        "physical": False,
        "prospective": False,
        "approved": False,
        "static_fs": STATIC,
        "tolerance_fs": REQUEST,
        "source": PINS,
        "outcomes": outcomes,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    opt = cli.parse_args()
    raw = formatted(study())
    if opt.out:
        write(opt.out, {"ties.json": raw})
    require(
        ((opt.out or s.ROOT) / "ties.json").read_bytes() == raw, "changed tied optima"
    )
