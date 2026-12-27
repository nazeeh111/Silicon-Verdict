"""Check permanent offsets directly, without importing the assignment solver."""

import json
from collections import Counter
from fractions import Fraction as Q
from itertools import product

from ...program import need
from . import cases

LIMIT = 25000
RADII = (0, 5000, 10000, LIMIT)


def possible(items, side):
    menus = []
    for table, a, b, _ in items.values():
        name = a if side == 1 else b
        comparisons = []
        for candidate, row in table.items():
            gap = max(x - y for x, y in zip(table[name], row, strict=True))
            comparisons.append((gap, name.split("-", 1)[1], candidate.split("-", 1)[1]))
        peak = max(c[0] for c in comparisons)
        menus.append([term for term in comparisons if term[0] + 2 * LIMIT >= peak])
    out = []
    for combo in product(*menus):
        counts = Counter(c[1] for c in combo)
        counts.subtract(c[2] for c in combo)
        out.append((sum(c[0] for c in combo), counts))
    return out


def actual(items, names, offsets, radius):
    by_type = dict(zip(names, map(Q, offsets), strict=True))
    need(
        len(by_type) == len(names) and all(abs(x) <= radius for x in by_type.values()),
        "out-of-box bias",
    )
    effect = Q()
    for table, a, b, _ in items.values():
        adjusted = {
            k: [Q(v) + by_type[k.split("-", 1)[1]] for v in row]
            for k, row in table.items()
        }
        minima = list(map(min, zip(*adjusted.values(), strict=True)))
        gains = [
            max(x - y for x, y in zip(adjusted[j], minima, strict=True)) for j in (a, b)
        ]
        effect += gains[0] - gains[1]
    return effect


def directed(left, right, methods, reported, root=None):
    """For each possible left choice prove the right side suffices.

    Each right tuple gives a valid linear upper bound, independent of
    whether the tuple can be active. Only the supplied witnesses are
    needed to show attainability.
    """
    for p, u in left:
        best = {r: None for r in RADII}
        before = False
        for q, v in right:
            width = sum(abs(u[j] - v[j]) for j in methods)
            diff = p - q
            if (
                root is not None
                and diff < 0
                and (not width or diff + root * width <= 0)
            ):
                before = True
            for r in RADII:
                cost = diff + width * r
                if best[r] is None or cost < best[r]:
                    best[r] = cost
        need(all(best[r] <= reported[r] for r in RADII), "unproved bound")
        if root is not None:
            need(before, "an earlier tie is not ruled out")


def confirm(items, doc):
    need(
        doc["changes"] == list(items) and doc["constant_zero"] is (not items),
        "switch list",
    )
    pairs = doc["bounds_fs"]
    need(set(pairs) == set(map(str, RADII)), "unrecognized budget")
    if not items:
        need(
            all(pair == ["0", "0"] for pair in pairs.values())
            and doc["tie_radius_fs"] == "0"
            and set(doc) == {"bounds_fs", "changes", "constant_zero", "tie_radius_fs"},
            "identity",
        )
        return 0
    names = doc["methods"]
    need(
        all([j.split("-", 1)[1] for j in t] == names for t, _, _, _ in items.values()),
        "method labels",
    )
    lo, hi = {}, {}
    for r in RADII:
        left, right = doc["extremal_offsets_fs"][str(r)]
        low, high = map(Q, pairs[str(r)])
        need(
            actual(items, names, left, r)
            == low
            <= high
            == actual(items, names, right, r),
            "bad endpoint",
        )
        lo[r] = -low
        hi[r] = high
    need(lo[0] == -hi[0], "nominal")
    root = Q(doc["tie_radius_fs"])
    need(hi[0] != 0 or root == 0, "nominal tie must have zero radius")
    need(
        0 <= root <= LIMIT and actual(items, names, doc["tie_offsets_fs"], root) == 0,
        "unattained tie",
    )
    first, second = possible(items, 1), possible(items, 2)
    need(
        [len({tuple(d[k] for k in names) for _, d in side}) for side in (first, second)]
        == doc["states"],
        "slope count",
    )
    directed(first, second, names, hi, root if hi[0] < 0 else None)
    directed(second, first, names, lo, root if hi[0] > 0 else None)
    return len(first) * len(second)


def run():
    data = cases.load()
    report = json.loads((cases.ROOT / "permanent.json").read_bytes())
    need(
        report["schema"] == "sv-method-offsets-1"
        and report["unit"] == "fs"
        and report["per_task_reference"] == "a38bce0780d22762375030ab83f11efed9f1fe78"
        and report["inputs"] == cases.FILES
        and report["physical"] is report["approved"] is False
        and report["primary"] == "post_hoc"
        and report["cap"] == LIMIT
        and report["cohorts"].keys() == data.keys(),
        "evidence class",
    )
    for stage, choices in data.items():
        summary = report["cohorts"][stage]
        need(choices.keys() == summary.keys(), "missing selector")
        n = sum(confirm(items, summary[k]) for k, items in choices.items())
        print(
            stage,
            n,
            "pairs before grouping. Verified all bounds, witnesses and first ties.",
        )


if __name__ == "__main__":
    run()
