"""Separate a mean of relative losses from two averages of selected scores.

This check applies every original choice to the original rows. There is no
gain correction, optimization, or conversion to measured circuit energy.
"""

import argparse
import csv
import hashlib
import json
from decimal import Decimal, localcontext
from fractions import Fraction as F
from pathlib import Path

BASE = Path(__file__).resolve().parent / "records"
PATH = BASE / "weighting.json"
POLICIES = ("Decision", "Fit", "Distance", "Center", "Speed", "Interpolate")
SHA = {
    "assessment.csv": "3269795fca59fa89bbce59ecf4459557d058b5cd8de87aa199f0156663676fee",
    "choices.csv": "c1c2d00ea53529728dc5f5b6e2bd7a6e4f5796739e9a3f302763133e06fdfcb8",
    "results.json": "16532e16cf044a421a2860de8899bf55b5e1aa7073bc2612bc387d0f84f59e42",
}
N = 2040
POWER = 19
UNITS = 10**15
EXTRA = 10**9


def need(ok, why):
    if not ok:
        raise ValueError("score weighting: " + why)


def records(label):
    return list(csv.reader((BASE / label).read_text("ascii").splitlines()))[1:]


def add(queue, value):
    k, r = divmod(value.numerator * UNITS * EXTRA, value.denominator)
    queue[0] += k
    queue[1] += k + (r > 0)


def envelope(queue):
    d = N * EXTRA
    return [queue[0] // d, -((-queue[1]) // d)]


def audit():
    for name, digest in SHA.items():
        need(hashlib.sha256((BASE / name).read_bytes()).hexdigest() == digest, name)
    registered = json.loads((BASE / "results.json").read_bytes())["scores"]
    x = records("assessment.csv")
    need(len(x) == 1020 and all(row[-1] == "ok" for row in x), "observation status")
    cost = {
        tuple(map(int, (i, v, n, p))): 10**POWER * abs(F(c)) / F(f) ** 2
        for i, v, n, p, f, c, _ in x
    }
    choices = records("choices.csv")
    need(len(cost) == 1020 and len(choices) == N, "denominators")
    keys = ("mean_relative_regret", "mean_C_x1e19", "mean_VC_x1e19")
    names = (*POLICIES, "lower_in_each_pair")
    bins = {name: [[0, 0] for _ in keys] for name in names}
    for v, n, p, i, j, *actions in choices:
        t = int(v), int(n), int(p)
        a, b = cost[int(i), *t], cost[int(j), *t]
        best = min(a, b)
        for name, pick in zip(names, [*actions, "best"], strict=True):
            selected = {"L": a, "R": b, "best": best}[pick]
            for q, y in zip(
                bins[name],
                (selected / best - 1, selected, F(t[0], 100) * selected),
                strict=True,
            ):
                add(q, y)
    report = {
        k: {name: envelope(bins[name][ix]) for name in names}
        for ix, k in enumerate(keys)
    }
    for name in POLICIES:
        need(
            report[keys[0]][name] == registered[name]["mean"], "relative regret " + name
        )
    leaders = {}
    for k, leader in zip(keys, ("Speed", "Fit", "Speed"), strict=True):
        scores = report[k]
        need(
            all(
                scores[leader][1] < scores[other][0]
                for other in POLICIES
                if other != leader
            ),
            k + " leader",
        )
        leaders[k] = leader
    return {
        "data_sha256": SHA,
        "comparisons": N,
        "units_per_displayed_value": UNITS,
        "external_only": True,
        "post_hoc": True,
        "calibrated_energy": False,
        "selected_means": report,
        "lowest_of_six": leaders,
    }


def check_decimal(cert):
    # Second path uses original decimal strings, with each selected mean
    # computed down a full column instead of by row-wise accumulation.
    with localcontext() as ctx:
        ctx.prec = 75
        raw = {}
        for row in records("assessment.csv"):
            raw[tuple(row[:4])] = abs(Decimal(row[5])) / (
                Decimal(row[4]) * Decimal(row[4])
            )
        choices = records("choices.csv")
        for q, name in enumerate((*POLICIES, "lower_in_each_pair")):
            totals = [Decimal(0)] * 3
            for v, n, p, i, j, *actions in choices:
                left = raw[i, v, n, p]
                right = raw[j, v, n, p]
                base = min(left, right)
                selected = base if q == 6 else (right if actions[q] == "R" else left)
                totals[0] += (selected - base) / base
                totals[1] += selected
                totals[2] += selected * Decimal(v) / 100
            for key, s, e in zip(
                ("mean_relative_regret", "mean_C_x1e19", "mean_VC_x1e19"),
                totals,
                (0, 19, 19),
                strict=True,
            ):
                lo, hi = cert["selected_means"][key][name]
                need(
                    hi - lo in (0, 1) and lo <= s * 10**e * UNITS / N <= hi,
                    key + " " + name,
                )
    return len(choices)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    result = audit()
    need(check_decimal(result) == N, "decimal replay")
    expected = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    if parser.parse_args().save:
        with PATH.open("xb") as fd:
            fd.write(expected)
    need(expected == PATH.read_bytes(), "changed report")
    print("Recorded choices only. Lowest of the six", result["lowest_of_six"])
