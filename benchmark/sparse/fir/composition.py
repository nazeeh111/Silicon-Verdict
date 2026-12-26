"""Post-result sensitivity to the frequencies of whole task families.

Error boxes are the ones already scored. Within each family the conditional
distribution is fixed. The family frequencies may move in total variation.
Compute an attaining distribution and independently check a dual lower bound.
"""

import argparse
import csv
import json
from fractions import Fraction as Q

from ..program import canonical
from . import audit
from .certificate import PARTS, RADII, check

PATH = audit.HERE / "records/composition.json"


def mean(v):
    return sum(v, Q()) / len(v)


def distance(weights):
    n = len(weights)
    return sum(abs(w - Q(1, n)) for w in weights) / 2


def critical(values):
    """Minimum TV from uniform to reach a nonnegative mean, or None."""
    v = tuple(map(Q, values))
    check(v, "empty domain")
    n = len(v)
    base = mean(v)
    best = max(v)
    if best < 0:
        return None
    mass = [Q(1, n)] * n
    target = v.index(best)
    gap = [best - x for x in v]
    deficit = -base
    for i in sorted(range(n), key=gap.__getitem__, reverse=True):
        if deficit <= 0:
            break
        check(gap[i] > 0, "no improving transfer")
        take = min(mass[i], deficit / gap[i])
        mass[i] -= take
        mass[target] += take
        deficit -= take * gap[i]
    d = distance(mass)
    # For any price z>0 the maximum gain is at most
    # d*z + E_uniform[(best - value - z)_+]. A single tight price
    # proves no smaller d suffices. Add a positive price for a flat panel.
    price = max(
        sorted((set(gap) | {Q(1)}) - {Q(0)}),
        key=lambda z: (-base - mean([max(0, g - z) for g in gap])) / z,
    )
    if d == 0:
        price = None
    answer = {
        "distance": str(d),
        "weights": list(map(str, mass)),
        "price": None if price is None else str(price),
    }
    verify(v, answer)
    return answer


def verify(values, answer):
    v = tuple(map(Q, values))
    check(v, "empty domain")
    if answer is None:
        check(max(v) < 0, "a tie can be reached")
        return
    p = list(map(Q, answer["weights"]))
    d = Q(answer["distance"])
    check(
        len(v) == len(p)
        and sum(p) == 1
        and min(p) >= 0
        and distance(p) == d
        and sum(a * b for a, b in zip(p, v, strict=True)) >= 0,
        "infeasible probabilities",
    )
    if d == 0:
        check(mean(v) >= 0 and answer["price"] is None, "wrong zero")
        return
    z = Q(answer["price"])
    check(
        z > 0 and mean(v) + d * z + mean([max(0, max(v) - x - z) for x in v]) == 0,
        "not a sharp distance",
    )


def cohort(name):
    """Orient each original contrast toward its opposite conclusion."""
    filters = name == "fir"
    root = audit.HERE.parent / name / "records"
    with (root / "tasks.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    old = json.loads(
        audit.read(root / ("offsets.json.z" if filters else "certificates.json.z"))
    )
    n = 8 if filters else 3
    sign = 1 if filters else -1
    field = "family" if filters else "products"
    keys = sorted({int(t[field]) for t in rows})
    check(
        keys == list(range(n))
        and len(rows) == 8 * n
        and all(t["status"] == "complete" for t in rows)
        and sum(sign * int(t["mapped_minus_fitted_fs"]) for t in rows) < 0,
        "different population",
    )
    result = {}
    for unit in ("source", "mapped"):
        for part in PARTS:
            label = unit + "-" + part
            records = []
            for r in RADII:
                groups = [[] for _ in keys]
                separate = []
                for t in rows:
                    x = y = 0
                    if t["mapped"] != t["fitted"]:
                        cell = old[t["task"]][label]["radii"][str(r)]
                        x = (
                            sign
                            * cell["high" if filters else "low"]["value_quarter_fs"]
                        )
                        a, b = int(t["mapped_fs"]), int(t["fitted_fs"])
                        if not filters:
                            a, b = b, a
                        # Separate Lipschitz bounds with the decision held
                        # fixed. Cancel unchanged choices and clip at zero.
                        y = 4 * (a + 2000 * r - max(0, b - 2000 * r))
                        check(x <= y, "paired bound exceeds relaxation")
                    groups[int(t[field])].append(x)
                    separate.append(y)
                check(all(len(g) == 8 for g in groups), "wrong group size")
                totals = list(map(sum, groups))
                bound = critical(totals)
                verify(totals, bound)
                records.append(
                    {
                        "radius_ps": r,
                        "group_sums_quarter_fs": totals,
                        "toward_zero_quarter_fs": sum(totals),
                        "separate_quarter_fs": sum(separate),
                        "first": bound,
                    }
                )
            result[label] = records
    return {
        "classification": "mapped_better" if filters else "fitted_better",
        "groups": keys,
        "group_size": 8,
        "orientation": sign,
        "models": result,
    }


def study():
    return {
        "schema": "sv-family-total-variation-v1",
        "posthoc": True,
        "physical": False,
        "approved": False,
        "accumulate": cohort("accumulate"),
        "fir": cohort("fir"),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    d = study()
    buf = canonical(d)
    if p.parse_args().record and not PATH.exists():
        with PATH.open("xb") as f:
            f.write(buf)
    check(PATH.read_bytes() == buf, "different composition report")
    for k in ("accumulate", "fir"):
        for m in ("source-free", "source-shared"):
            for a in d[k]["models"][m]:
                print(
                    k,
                    m,
                    a["radius_ps"],
                    a["toward_zero_quarter_fs"],
                    a["separate_quarter_fs"],
                    a["first"] and a["first"]["distance"],
                )
