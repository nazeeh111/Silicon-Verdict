"""Independent corner replay for the conditional, post-timeout supplement."""

from fractions import Fraction
from itertools import product

from .vertices import need


def identity(rows, labels):
    # Different implementation of alias compression, retaining first appearances.
    indices = []
    representatives = []
    costs = []
    for name in labels:
        row = rows[name]
        if row["mapped"] in indices:
            continue
        indices.append(row["mapped"])
        representatives.append(name)
        costs.append((int(row["left_tt"]), int(row["right_tt"])))
    return indices, representatives, costs


def exhaustive(costs, i, j, radius, witness):
    lo, hi = 1000000 - radius, 1000000 + radius
    options = [(max(l * lo, r * lo), max(l * hi, r * hi)) for l, r in costs]
    # Compare ratios by integer cross-products; do not form a float.
    worst, best = None, None
    count = 0
    for assignment in product(*options):
        count += 1
        delta, fastest = assignment[i] - assignment[j], min(assignment)
        if best is None or delta * best[1] < best[0] * fastest:
            best = (delta, fastest)
        if worst is None or delta * worst[1] > worst[0] * fastest:
            worst = (delta, fastest)
    need(len(witness) == 2, "one endpoint absent")
    for bits, (target, denominator) in zip(witness, (best, worst)):
        need(type(bits) is int and 0 <= bits < count, "illegal witness")
        values = [opt[(bits // (2**n)) % 2] for n, opt in enumerate(options)]
        need(
            (values[i] - values[j]) * denominator == target * min(values),
            "nonattaining witness",
        )
    baseline = [max(pair) for pair in costs]
    normal = Fraction(100 * (baseline[i] - baseline[j]), min(baseline))
    return (
        normal,
        Fraction(100 * best[0], best[1]),
        Fraction(100 * worst[0], worst[1]),
        count,
    )


def check_missing(proof, case, picks):
    left = int(case["digits"]["left_tt"])
    need(
        case["digits"]["right_tt"] == "" and proof["observed_left_fs"] == left,
        "inserted period",
    )
    costs = {
        k: max(int(v["left_tt"]), int(v["right_tt"]))
        for k, v in case.items()
        if k != "digits"
    }
    need(
        proof["task"] == "k33x49"
        and proof["missing"] == ["digits", "right"]
        and proof["best_observed"] == min(costs, key=costs.get)
        and proof["best_observed_fs"] == min(costs.values()),
        "wrong best graph",
    )
    p = proof["last_safe_ppm"]
    need(type(p) is int and 0 <= p < 999999, "bad radius")
    residual = []
    for q in (p, p + 1):
        maximum_best = min(v * (1000000 + q) for v in costs.values())
        minimum_unknown = left * (1000000 - q)
        residual.append(minimum_unknown - maximum_best)
    need(
        residual[0] >= 0 > residual[1] and residual == proof["gap_fs_times_million"],
        "unsafe bracket",
    )
    e = Fraction(*proof["radius"])
    need(left * (1 - e) == min(costs.values()) * (1 + e), "wrong crossover")
    methods = (
        "pair_learned",
        "pair_conventional",
        "learned",
        "analytic",
        "signed",
        "mapped_fs",
    )
    need(
        proof["decisions"] == {s: picks[s] for s in methods}
        and all(picks[s] in costs for s in methods),
        "unobserved policy",
    )
    need(
        picks["pair_learned"] == picks["pair_conventional"] == "signed"
        and case[picks["learned"]]["mapped"] == case[picks["analytic"]]["mapped"],
        "false shared decision",
    )
    return p


def verify(report, panels, case, decisions):
    need(
        report["full_contrast_withheld"] is True
        and report["physical"] is False
        and report["approved"] is False
        and report["unresolved"] == 1,
        "inflated claim",
    )
    labels = (
        "direct",
        "binary",
        "signed",
        "skew",
        "shared",
        "joint",
        "analytic",
        "learned",
        "digits",
    )
    key = "k33x49"
    safe = check_missing(report["proof"], case, decisions[key])
    expected = (
        "pair_learned_vs_pair_conventional",
        "learned_vs_analytic",
        "learned_vs_signed",
        "learned_vs_mapped_fs",
    )
    need(
        report["proof"]["zero_for_every_completion"] == list(expected[:2]),
        "false cancellation",
    )
    all_rows = {**panels, key: case}
    need(
        len(all_rows) == 88 and all(len(rows) == 9 for rows in all_rows.values()),
        "frame",
    )
    need(
        report["frame"]
        == {
            "label": 792,
            **{
                key: sum(
                    len({v[key] for v in rows.values()}) for rows in all_rows.values()
                )
                for key in ("rtl", "mapped")
            },
        },
        "unit counts",
    )
    records = {
        t: identity(rows, labels if t != key else labels[:-1])
        for t, rows in all_rows.items()
    }
    count = 0
    for group, rows in (
        ("observed_tasks", panels),
        ("every_positive_completion_if_eligible", all_rows),
    ):
        population = sorted(rows)
        info = report[group]
        need(
            info["representatives"] == {t: records[t][1] for t in population}
            and set(info["contrasts"]) == set(expected),
            "wrong representative order",
        )
        for comparison in expected:
            stats = info["contrasts"][comparison]
            rules = comparison.split("_vs_")
            pairs = [
                [
                    records[t][0].index(rows[t][decisions[t][rule]]["mapped"])
                    for rule in rules
                ]
                for t in population
            ]
            need(
                stats["tasks"] == population
                and stats["filtered_graph_choices"] == pairs
                and stats["distinct_decisions"] == sum(i != j for i, j in pairs),
                "choices",
            )
            threshold = stats["first_ambiguous_ppm"]
            need(type(threshold) is int and 1 <= threshold < 1000000, "ambiguous grid")
            grid = {
                0,
                1000,
                5000,
                10000,
                20000,
                50000,
                100000,
                threshold - 1,
                threshold,
            }
            need(
                [s["ppm"] for s in stats["probes"]] == sorted(grid),
                "incomplete brackets",
            )
            for step in stats["probes"]:
                e = step["ppm"]
                masks = step["high_masks"]
                need(len(masks) == len(population), "witness coverage")
                entries = {}
                for t, (i, j), bits in zip(population, pairs, masks):
                    need(
                        t != key or i == j or e <= safe,
                        "unknown could change the oracle",
                    )
                    v = exhaustive(records[t][2], i, j, e, bits)
                    count += v[3]
                    entries[t] = v[:3]
                initial, low, high = [sum(column) for column in zip(*entries.values())]
                length = len(population)
                bounds = [low / length, high / length]
                need(
                    [Fraction(*b) for b in step["exact_pp"]] == bounds
                    and step["mean_pp"] == list(map(float, bounds))
                    and stats["original_mean_pp"] == float(initial / length),
                    "wrong mean",
                )
                need((low <= 0 <= high) == (e >= threshold), "incorrect boundary")
                movement = {
                    t: a - b if initial > 0 else c - a
                    for t, (a, b, c) in entries.items()
                }
                need(min(movement.values()) >= 0, "missing origin")
                prefix = []
                need_change = abs(initial)
                for t in sorted(movement, key=lambda t: (-movement[t], t)):
                    if need_change <= 0:
                        break
                    prefix.append(t)
                    need_change -= movement[t]
                if need_change > 0:
                    need(
                        step["tasks"] is step["fewest_tasks"] is None,
                        "unattainable reversal",
                    )
                else:
                    need(
                        step["tasks"] == prefix and step["fewest_tasks"] == len(prefix),
                        "sparse witness",
                    )
    return count
