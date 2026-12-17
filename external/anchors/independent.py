"""Separate high precision replay from the released numerical tables.

This file does not import the allocation, policy, scoring or acquisition code.
"""

import csv
import heapq
import json
from decimal import ROUND_HALF_UP, localcontext
from decimal import Decimal as D
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = HERE / "records"
RULES = ("Decision", "Fit", "Distance", "Center", "Speed", "Interpolate")
PROFILES = list(product([73, 80, 87], [-193, -98, -5], [5, 98, 193]))


def verify(test, reason):
    if not test:
        raise ValueError("Independent calibration check failed for " + reason)


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def csv_read(path):
    with path.open(newline="", encoding="ascii") as file:
        return list(csv.reader(file))


def draw():
    previous = {
        tuple(map(int, fields[1:4]))
        for fields in csv_read(HERE.parent / "darus/data/fit.csv")[1:]
    }
    verify(len(previous) == 359 and previous.isdisjoint(PROFILES), "preceding sample")
    banned = previous | set(PROFILES)
    out = []
    for v in range(72, 89):

        def labels(supply=v):
            for n in range(0, -200, -1):
                for p in range(199, -1, -1):
                    if (not n and not p) or (
                        supply in (72, 88) and n in (-199, 0) and p in (0, 199)
                    ):
                        continue
                    if (supply, n, p) not in banned:
                        yield (
                            sha256(
                                f"sv-anchor-1|{supply}|{n}|{p}".encode()
                            ).hexdigest(),
                            (supply, n, p),
                        )

        out.extend(point for _, point in heapq.nsmallest(12, labels()))
    verify(len(set(out)) == 204, "target count")
    return sorted(out)


def parse(file, required):
    raw = csv_read(file)
    verify(
        raw[0] == ["dut", "vdd", "vbbn", "vbbp", "frequency", "vdd_current", "status"],
        "field order",
    )
    readings = {i: {} for i in required}
    for row in raw[1:]:
        i = int(row[0])
        t = tuple(map(int, row[1:4]))
        f, x, status = row[4:]
        verify(
            i in readings and t in required[i] and t not in readings[i], "row identity"
        )
        if status == "ok":
            f, x = D(f), D(x)
            verify(f.is_finite() and f > 0 and x.is_finite() and x != 0, "reading")
            readings[i][t] = (1 / f, abs(x) / f, abs(x) / f**2, 1 if x > 0 else -1)
        else:
            verify(
                not x and not f and status in ("invalid", "flagged", "absent"), "mask"
            )
            readings[i][t] = None
    verify(
        all(set(points) == required[i] for i, points in readings.items()), "omitted row"
    )
    return readings


def good(data):
    return all(data.values()) and len({x[3] for x in data.values()}) == 1


def ranks(x, y):
    return (x - y) / (x + y)


def reg(left, right, take_left):
    return (left if take_left else right) / min(left, right) - 1


def near_int(x):
    return int((x * 10**12).to_integral_value(rounding=ROUND_HALF_UP))


def grid(alloc):
    # Sort all columns once per point, then scan them in order for any proposed subset.
    weights = []
    sorted_ids = []
    for v, b, c in alloc:
        cols = [
            ((v - w) * 199) ** 2 + ((b - y) * 16) ** 2 + ((c - z) * 16) ** 2
            for w, y, z in PROFILES
        ]
        verify(min(cols) > 0, "target overlaps calibration")
        weights.append(cols)
        sorted_ids.append(
            sorted(range(len(PROFILES)), key=lambda k, cols=cols: (cols[k], k))
        )
    options = {}
    for s in combinations(range(27), 4):
        if 13 in s:
            options[s] = bytes(
                next(k for k in ranking if k in s) for ranking in sorted_ids
            )
    verify(len(options) == 2600, "restricted search")
    return options, weights


def table(alloc, points, roster):
    regrets = [[0] * 27 for _ in alloc]
    errors = [[0] * 27 for _ in alloc]
    for i, j in combinations(roster, 2):
        for idx, place in enumerate(PROFILES):
            est = ranks(points[i][place][2], points[j][place][2])
            for k, t in enumerate(alloc):
                val = points[i][t][2], points[j][t][2]
                regrets[k][idx] += near_int(reg(*val, est <= 0))
                errors[k][idx] += near_int((ranks(*val) - est) ** 2)
    return regrets, errors


def sum_at(seq, array):
    return sum(array[k][which] for k, which in enumerate(seq))


def check_fit(alloc, weights, options):
    for name, h in load(DATA / "inputs.json").items():
        verify(fingerprint(ROOT / name) == h, "plan " + name)
    requested = {
        i: set(PROFILES) | (set(alloc) if i < 6 else set()) for i in range(1, 11)
    }
    x = parse(DATA / "fit.csv", requested)
    meta = load(DATA / "issue.json")
    for label, name in (
        ("fit", "fit"),
        ("table", "objectives"),
        ("forecast", "choices"),
    ):
        verify(
            meta[label + "_sha256"] == fingerprint(DATA / (name + ".csv")),
            label + " SHA-256",
        )
    for i, values in x.items():
        active = [q for q in values.values() if q]
        verify(
            meta["files"][str(i)]
            == {
                "current_signs": sorted({q[-1] for q in active}),
                "usable": len(active),
                "total": len(values),
            },
            "input accounting",
        )
    users = [i for i in range(1, 6) if good(x[i])]
    verify(
        len(users) >= 4 and meta["complete_development"] == users, "development devices"
    )
    verify(meta["project_hardware"] is meta["fabrication_approval"] is False, "tier")
    losses, fit = table(alloc, x, users)
    scores = {}
    for row in csv_read(DATA / "objectives.csv")[1:]:
        key = tuple(map(int, row[:4]))
        verify(key in options and key not in scores, "duplicate calibration")
        scores[key] = tuple(sum_at(options[key], t) for t in (losses, fit, weights))
        verify(scores[key] == tuple(map(int, row[4:])), "empirical score")
    verify(set(scores) == set(options), "all calibration settings")
    selected = {}
    trained = {}
    for idx, m in enumerate(RULES[:3]):
        value, s = min((v[idx], s) for s, v in scores.items())
        group = [k for k, terms in scores.items() if terms[idx] == value]
        verify(
            meta["rules"][m] == {"set": list(s), "ties": len(group), "score": value},
            "minimizer " + m,
        )
        selected[m] = s
        trained[m] = group
    verify(
        sorted(set().union(*selected.values())) == meta["union_indices"],
        "all calibration costs",
    )
    verify(
        meta["training_sets"] == len(options)
        and meta["pairs_per_target"] == 10
        and meta["acquired_per_evaluation_device"] == 27
        and meta["target_settings"] == len(alloc),
        "resource counts",
    )
    return x, selected, trained


def check_choices(alloc, dev, options, weights, selection):
    selected = {
        **selection,
        "Speed": selection["Decision"],
        "Center": (13,),
        "Interpolate": selection["Fit"],
    }
    ledger = csv_read(DATA / "choices.csv")
    verify(
        ledger[0] == ["vdd", "vbbn", "vbbp", "left", "right", *RULES], "choice labels"
    )
    out = {}
    for (n, (i, j)), row in zip(
        product(range(len(alloc)), combinations(range(6, 11), 2)),
        ledger[1:],
        strict=True,
    ):
        t = alloc[n]
        verify(tuple(map(int, row[:5])) == (*t, i, j), "decision frame")
        choices = {}
        for m, ticket in zip(RULES, row[5:], strict=True):
            ids = selected[m]
            trace = [(dev[i][PROFILES[jj]], dev[j][PROFILES[jj]]) for jj in ids]
            if any(a is None or b is None for a, b in trace):
                label = "-"
            else:
                if m == "Interpolate":
                    pred = sum(
                        ranks(a[2], b[2]) / weights[n][q]
                        for q, (a, b) in zip(ids, trace, strict=True)
                    )
                else:
                    k = 13 if m == "Center" else options[ids][n]
                    col = 0 if m == "Speed" else 2
                    a, b = trace[ids.index(k)]
                    pred = a[col] - b[col]
                label = "=" if not pred else "R" if pred > 0 else "L"
            verify(ticket == label, f"choice {m} at {t} on {i} and {j}")
            choices[m] = ticket
        out[t, i, j] = choices
    return out


def inside(box, z):
    verify(
        len(box) == 2
        and all(type(v) is int for v in box)
        and 0 <= box[1] - box[0] <= 2,
        "rounding precision",
    )
    verify(
        D(box[0]) - D("1e-62") <= z * 10**15 <= D(box[1]) + D("1e-62"),
        "outward rounding",
    )


def verify_difference(rows, m, item):
    count = better = worse = swaps = 0
    summed = [D(0)] * 3
    for obs, a, b in rows:
        left = obs["Decision"] != "R"
        other = obs[m] != "R"
        swaps += left != other
        costs = []
        for k in range(3):
            scale = (D(201) / 199) ** (3 * (k - 1))
            terms = (a[2] * scale, b[2])
            costs.append(reg(*terms, left) - reg(*terms, other))
        summed[0] += min(costs)
        summed[1] += costs[1]
        summed[2] += max(costs)
        better += costs[1] < 0
        worse += costs[1] > 0
        count += 1
    verify(
        (item["n"], item["swaps"], item["better"], item["worse"])
        == (count, swaps, better, worse),
        "contrast",
    )
    if count:
        inside(item["mean_delta"], summed[1] / count)
        lo, hi = item["perturbed_outer"]
        inside([lo, lo + 2], summed[0] / count)
        inside([hi - 2, hi], summed[2] / count)
    else:
        verify(
            item["mean_delta"] is item["perturbed_outer"] is None, "missing contrast"
        )


def audit(complete=True):
    alloc = draw()
    options, weights = grid(alloc)
    dev, selection, trained = check_fit(alloc, weights, options)
    choices = check_choices(alloc, dev, options, weights, selection)
    verify(len(choices) == 2040, "choice count")
    print(
        "All 2,600 calibration sets and 12,240 choices match at 90-digit precision.",
        flush=True,
    )
    if not complete:
        return
    cohort = range(6, 11)
    test = parse(DATA / "assessment.csv", {i: set(alloc) for i in cohort})
    result = load(DATA / "results.json")
    verify(
        result["assessment_sha256"] == fingerprint(DATA / "assessment.csv")
        and result["issue_sha256"] == fingerprint(DATA / "issue.json")
        and result["choices_sha256"] == fingerprint(DATA / "choices.csv"),
        "evaluation identity",
    )
    verify(
        result["project_hardware"] is result["fabrication_approval"] is False
        and result["external"] is True,
        "scope",
    )
    eligible = {}
    seen = {}
    for i in cohort:
        points = dev[i] | test[i]
        sign = sorted({q[3] for q in points.values() if q})
        eligible[i] = len(sign) == 1
        seen[i] = good(points)
        verify(
            result["files"][str(i)]
            == {
                "all_rows_valid": good(points),
                "current_signs": sign,
                "target_usable": sum(bool(v) for v in test[i].values()),
                "target_total": len(alloc),
            },
            "completeness",
        )
    rows = {}
    for (t, i, j), obs in choices.items():
        if (
            eligible[i]
            and eligible[j]
            and test[i][t]
            and test[j][t]
            and "-" not in obs.values()
        ):
            rows[t, i, j] = obs, test[i][t], test[j][t]
    n = len(rows)
    verify(n == result["paired"] and result["attempts"] == 2040, "coverage")
    for m in RULES:
        summary = result["scores"][m]
        if n == 0:
            verify(summary is None, "no data")
            continue
        losses = []
        strict = changes = tie = ties = 0
        for obs, a, b in rows.values():
            losses.append([reg(a[k], b[k], obs[m] != "R") for k in range(3)])
            tie += obs[m] == "="
            ties += a[2] == b[2]
            if obs[m] != "=" and a[2] != b[2]:
                changes += losses[-1][2] > 0
                strict += 1
        for col, label in enumerate(
            ("mean_period_loss", "mean_supply_ratio_loss", "mean")
        ):
            inside(summary[label], sum(row[col] for row in losses) / n)
        inside(summary["max"], max(row[2] for row in losses))
        verify(
            (
                summary["n"],
                summary["strict_reversals"],
                summary["strict"],
                summary["cost_ties"],
                summary["prediction_ties"],
                summary["wrong"],
            )
            == (n, changes, strict, ties, tie, sum(row[2] > 0 for row in losses)),
            "rank accounting",
        )
    for m in RULES[1:]:
        verify_difference(rows.values(), m, result["decision_minus"][m])
    for i in cohort:
        verify_difference(
            [v for (_, a, b), v in rows.items() if i != a and i != b],
            "Fit",
            result["delete_device"][str(i)],
        )
    for i, j in combinations(cohort, 2):
        verify_difference(
            [v for (_, a, b), v in rows.items() if (a, b) == (i, j)],
            "Fit",
            result["per_pair"][f"{i}-{j}"],
        )
    decision = "withheld"
    if all(seen.values()):
        a, b = result["decision_minus"]["Fit"]["mean_delta"]
        decision = (
            "strictly lower"
            if b < 0
            else "not lower"
            if a >= 0
            else "unresolved by outward rounding"
        )
        costs, _ = table(alloc, {i: dev[i] | test[i] for i in cohort}, cohort)
        totals = {key: sum_at(seq, costs) for key, seq in options.items()}
        diag = result["retrospective"]
        verify(
            min((v, k) for k, v in totals.items())
            == (diag["best"], tuple(diag["best_set"])),
            "hindsight",
        )
        for m, group in trained.items():
            v = [totals[k] for k in group]
            verify(
                diag["ties"][m]
                == {
                    "count": len(v),
                    "minimum": min(v),
                    "maximum": max(v),
                    "selected": totals[selection[m]],
                },
                "training sensitivities",
            )
    else:
        verify(result["retrospective"] is None, "unavailable hindsight")
    verify(decision == result["primary"], "primary outcome")
    print(
        "Independent replay passed",
        n,
        "external pairs. No project hardware validation.",
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issue-only", action="store_true")
    with localcontext() as ctx:
        ctx.prec = 90
        audit(not parser.parse_args().issue_only)
