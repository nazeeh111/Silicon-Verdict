"""Minimize conditional decision loss under ambiguity in register labels."""

import argparse
import json
from collections import Counter
from functools import lru_cache
from itertools import combinations, combinations_with_replacement, permutations

from manufacturing.records import digest, formatted, require

from . import reader
from . import signatures as sig

HERE = sig.HERE
RECORDS = HERE.parents[2] / "asic/fourway/records"
PLAN = "c06745401b0ff76d01418026047c549f7082ff04"
PINS = {
    HERE
    / "decision-plan.md": "555bf7b63bf6c8653f897cf37aaac4e12415a61366acad2da6cea33edc485646",
    RECORDS
    / "outcome.json": "ecba27246e96ea1f6d4554d6f8b8f7260710d81d07a31aa35df4bdae3d40303d",
    RECORDS
    / "four/four.json": "0be4b73ac464ed5e675a84e1e900bc3c968d2c114bb3b74d75b974aef567144c",
    RECORDS
    / "exchange4/exchange4.json": "c33f431d4ce94ffdd69a2dfdec43da049897fc6bf180ad6d44f664af47473478",
}
ORDER = (2, 3, 0, 1)
CORNERS = ("ff", "tt", "ss")
RADII = (0, 25000)
PAIRS = tuple(combinations(range(4), 2))
MENUS = ("any", "balanced", "issued")
SETS = ("released", "duplicated")
SCORES = HERE / "choices.json"


def source():
    require(
        all(digest(k.read_bytes()) == p for k, p in PINS.items()),
        "different time or question",
    )
    original = json.loads((RECORDS / "outcome.json").read_bytes())
    vectors = {}
    for i, mode in enumerate(reader.MODES):
        locked = json.loads((RECORDS / mode / (mode + ".json")).read_bytes())
        require(
            locked["mode"] == mode
            and locked["approved"] is locked["physical"] is False,
            "changed placement",
        )
        labels = reader.ROLES[i]
        for c in CORNERS:
            stat = locked["answers"]["static"][c]
            entries = stat["registers"]["held_max"]
            time = []
            for j in range(6, 14):
                lanes = [entries[str(8 * j + k)]["fs"] for k in range(8)]
                require(
                    all(type(t) is int and t > 0 for t in lanes)
                    and max(lanes) == stat["bank_fs"][str(j)],
                    "endpoints",
                )
                time.append(max(lanes))
            row = original["layouts"][mode]["static"][c]
            require(
                row["clear"]
                and row["lanes_fs"] == {str(j + 6): v for j, v in enumerate(time)}
                and all(
                    j + 6 in row["groups"][sig.NAMES[g]] for j, g in enumerate(labels)
                ),
                "wrong group",
            )
            vectors[mode + "/" + c] = (labels, tuple(time))
    return vectors


def ordered(kind, n):
    if kind == "issued":
        return sorted(set(combinations(reader.masks()[1:], n)))
    require(kind in MENUS, "menu")
    # A mask and its complement separate exactly the same method pairs.
    pool = range(8) if kind == "any" else (3, 5, 6)
    return list(combinations_with_replacement(pool, n))


def contrast(schedule):
    return tuple(
        sum(((mask >> i) ^ (mask >> j)) & 1 for mask in schedule) for i, j in PAIRS
    )


def graph(schedule):
    return sum(1 << j for j, d in enumerate(contrast(schedule)) if d >= 4)


@lru_cache(maxsize=2)
def alternatives(family):
    if family == "released":
        return reader.ROLES
    require(family == "duplicated", "attribution class")
    return tuple(sorted(set(permutations(reader.ROLES[0]))))


@lru_cache(maxsize=256)
def feasible(labels, family, excluded):
    # Define an edge for a pair that cannot have even one common damaged word.
    bad = set()
    for bit, (i, j) in enumerate(PAIRS):
        if (excluded >> bit) & 1:
            bad.update(((i, j), (j, i)))
    return tuple(
        z
        for z in alternatives(family)
        if all(pair not in bad for pair in zip(labels, z, strict=True))
    )


@lru_cache(maxsize=25000)
def penalties(scores, z):
    times = [0] * 4
    for t, label in zip(scores, z, strict=True):
        times[label] = max(times[label], t)
    return tuple(times[p] - min(times[j] for j in range(4) if p != j) for p in range(4))


@lru_cache(maxsize=1024)
def bound(labels, scores, family, excluded):
    hypotheses = feasible(labels, family, excluded)
    require(labels in hypotheses, "registered labels lost")
    maxima = [(-(10**20), ())] * 4
    for h in hypotheses:
        p = penalties(scores, h)
        for j in range(4):
            if p[j] > maxima[j][0]:
                maxima[j] = (p[j], h)
    choices = {}
    for r in RADII:
        # A slow shift of both chosen lanes and a fast shift of the other
        # lanes simultaneously realize the upper bound for this assignment.
        losses = [max(0, k + 2 * r) for k, _ in maxima]
        choice = min(ORDER, key=losses.__getitem__)
        alternative = maxima[choice][1]
        choices[str(r)] = {
            "method": sig.NAMES[choice],
            "loss_fs": losses[choice],
            "binary_fs": losses[2],
            "all_costs_fs": losses,
            "worst_attribution": "".join(map(str, alternative)),
        }
    return {"maps": len(hypotheses), "radius": choices}


def ambiguity(a, b, sequence):
    """Common damaged record, coded by 0, 1, or an erased dash per packet."""
    cols = []
    for x, y in zip(a, b, strict=True):
        mask = [(m >> x) & 1 for m in sequence]
        other = [(m >> y) & 1 for m in sequence]
        gap = [i for i, (s, t) in enumerate(zip(mask, other, strict=True)) if s != t]
        require(len(gap) <= 3, "identifiable assignment")
        if len(gap) == 3:
            mask[gap.pop()] = "-"
        if len(gap) == 2:
            mask[gap[0]] = other[gap[0]]
        cols.append("".join(map(str, mask)))
    return cols


def best(vectors, family, menu, n):
    options = ordered(menu, n)
    reps = {}
    for seq in options:
        reps.setdefault(graph(seq), seq)

    def assess(g):
        rows = {
            name: bound(labels, cost, family, g)
            for name, (labels, cost) in vectors.items()
        }
        all_losses = [x["loss_fs"] for v in rows.values() for x in v["radius"].values()]
        return (max(all_losses), sum(all_losses), reps[g]), rows

    candidates = [assess(g) for g in reps]
    rank, rows = min(candidates, key=lambda x: x[0])
    individual = {}
    for key in vectors:
        for r in RADII:
            loss, seq = min(
                (rws[key]["radius"][str(r)]["loss_fs"], score[2])
                for score, rws in candidates
            )
            individual[f"{key}/{r}"] = {"loss_fs": loss, "masks": seq}
    worst, aggregate, sequence = rank
    witness = None
    if worst:
        for name, details in rows.items():
            r = details["radius"]["25000"]
            if r["loss_fs"] == worst:
                a = vectors[name][0]
                b = tuple(map(int, r["worst_attribution"]))
                witness = {
                    "row": name,
                    "radius_fs": 25000,
                    "compatible_words": ambiguity(a, b, sequence),
                }
                break
        require(witness is not None, "no worst alternative")
    return {
        "packets": n,
        "masks": sequence,
        "distances": contrast(sequence),
        "orders": len(options),
        "graphs": len(reps),
        "max_loss_fs": worst,
        "sum_loss_fs": aggregate,
        "per_table": rows,
        "individual": individual,
        "witness": witness,
    }


def study():
    vectors = source()
    curves = {}
    for family in SETS:
        require(
            len(alternatives(family)) == (2 if family == "released" else 2520),
            "missing assignments",
        )
        for menu in MENUS:
            trials = [
                best(vectors, family, menu, n)
                for n in range(9 if menu == "issued" else 7)
            ]
            cells = list(trials[0]["individual"])
            independent = {
                k: next(
                    (v["packets"] for v in trials if not v["individual"][k]["loss_fs"]),
                    None,
                )
                for k in cells
            }
            curves[family + "/" + menu] = {
                "zero_at": next(
                    (v["packets"] for v in trials if not v["max_loss_fs"]), None
                ),
                "individual_zero_at": independent,
                "counts": sorted(Counter(independent.values()).items(), key=str),
                "budgets": trials,
            }
    return {
        "plan": PLAN,
        "study": "retrospective attribution sensitivity",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "unit": "fs",
        "methods": sig.NAMES[:4],
        "distances_in_order": PAIRS,
        "curves": curves,
        "vectors": vectors,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    report = study()
    data = formatted(report)
    if args.record:
        with SCORES.open("xb") as f:
            f.write(data)
    require(data == SCORES.read_bytes(), "different decisions")
    for k, v in report["curves"].items():
        print(
            k, v["zero_at"], v["counts"], [row["max_loss_fs"] for row in v["budgets"]]
        )
    print("Metadata sensitivity only", digest(data), "HOLD")


if __name__ == "__main__":
    main()
