"""Standalone score replay. Uses the Python standard library and published data only.

No imports from the optimizer, arithmetic generators, training routine or reporter.
The full Git/EDA path and netlist audit lives in binding.py.
"""

import argparse
import csv
import hashlib
import json
import math
import random
from collections import Counter
from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from statistics import fmean, pstdev

BASE = Path(__file__).resolve().parent
R = BASE / "records"
HISTORY = BASE.parent / "portability/records"
LABELS = ("direct", "binary", "signed", "skew", "shared", "joint")
CORNERS = ("ff", "tt", "ss")
ZONES = ("left", "right")


def expect(ok, reason):
    if not ok:
        raise ValueError(reason)


def hashof(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def doc(name):
    return json.loads((R / (name + ".json")).read_bytes())


def table(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def rows(name):
    return table(R / (name + ".csv"))


def collation():
    """Use prior published rows, including the pilot's reversed input pairs."""
    old = {"k03x05", "k05x07", "k03x09", "k07x11", "k11x13", "k07x19"}
    for name, n in (
        ("data/transfer/routes.csv", 24),
        ("benchmark/recoding/records/routes.csv", 12),
        ("benchmark/portability/records/fpga.csv", 12),
    ):
        layer = {r["task"] for r in table(BASE.parents[1] / name)}
        expect(len(layer) == n and not old & layer, "overlap " + name)
        old |= layer
    all_ids = {f"k{a:02d}x{b:02d}" for a, b in combinations(range(3, 32, 2), 2)}
    expect(len(old) == 54 and old <= all_ids, "prior history")
    return sorted(all_ids - old)


def endpoint(view):
    slack = view["setup_slack_fs"]
    hold = view["hold_slack_fs"]
    expect(
        len(slack) == len(hold) == 8 and all(type(v) is int for v in slack + hold),
        "capture bits",
    )
    period = max(20000000 - t for t in slack)
    expect(
        period == view["period_fs"] > 0 and min(hold) == view["hold_fs"],
        "register period",
    )
    return period


def direction(x):
    return int(x > 0) - int(x < 0)


def winner(group, field):
    return min(LABELS, key=lambda k: group[k][field])


def first_stage(tasks):
    forecasts = doc("before-left")
    expect(
        forecasts["prior_to"] == "left" and forecasts["method_order"] == list(LABELS),
        "wrong first lock",
    )
    seen = {}
    artifacts = doc("fpga")
    initial = doc("prepare")
    expect(
        len(artifacts) == len(initial["panel"]) == 306
        and initial["device_tested"] is False,
        "source cohort",
    )
    wanted = [(t, m) for t in tasks for m in LABELS]
    for key, rec, net in zip(wanted, artifacts, initial["panel"], strict=True):
        t, m = key
        f = rec["row"]
        expect(
            (f["task"], f["method"]) == (net["task"], net["method"]) == key
            and net["proof"] is True
            and f["sat"] == "pass"
            and f["exhaustive"] == 65536
            and f["rtl_sha256"] == net["rtl"]
            and all(s not in net for s in ZONES),
            "stage identity",
        )
        times = []
        for k in ("11", "29", "47"):
            (entry,) = rec["routes"][k]["fmax"].values()
            result = round(1000000 / entry["achieved"])
            expect(
                result == f["seed_" + k + "_ps"] and entry["constraint"] == 12,
                "FPGA timing",
            )
            times.append(result)
        features = {k: f[k] for k in ("ticks", "depth", "gates", "lut", "adders")}
        features.update(ideal=endpoint(net["ideal"]), fpga=sorted(times)[1])
        expect(features == forecasts["features"][t][m], "first features")
        seen.setdefault(t, {})[m] = {
            **features,
            "mapped": net["mapped"],
            "rtl": net["rtl"],
        }
    for t, group in seen.items():
        baseline = group["signed"]
        candidates = [m for m in LABELS if m != "signed"]

        def criterion(m, group=group, b=baseline):
            a = group[m]
            signs = [
                direction(a[k] - b[k]) for k in ("ticks", "depth", "fpga", "ideal")
            ]
            return signs.count(1) * signs.count(-1), abs(
                a["fpga"] * b["ideal"] - b["fpga"] * a["ideal"]
            )

        challenge = max(candidates, key=criterion)
        reference = min(
            candidates,
            key=lambda m, t=t: hashlib.sha256(
                f"mirror-reference|{t}|{m}".encode()
            ).hexdigest(),
        )
        choices = forecasts["decisions"][t]
        expect(
            choices["comparisons"] == {"reference": reference, "challenge": challenge}
            and choices["fixed"] == list(LABELS)
            and choices["pick"]
            == {
                k: winner(group, k) for k in ("ticks", "depth", "ideal", "lut", "fpga")
            },
            "first choices",
        )
    return seen


def add_side(cohort, side):
    evidence = doc(side)
    expect(
        evidence["stage"] == side
        and evidence["device_tested"] is evidence["approval"] is False,
        "evidence role",
    )
    for record, (t, m) in zip(
        evidence["panel"], ((t, m) for t in cohort for m in LABELS), strict=True
    ):
        n = record[side]
        d = cohort[t][m]
        expect(
            (record["task"], record["method"], record["rtl"], record["mapped"])
            == (t, m, d["rtl"], d["mapped"])
            and record["proof"] is True
            and endpoint(record["ideal"]) == d["ideal"]
            and len(set(ZONES) & set(record)) == 1,
            "routed identity",
        )
        for corner in CORNERS:
            d[side + "_" + corner] = endpoint(n["views"][corner])
        timing = n["views"]
        tt = timing["tt"]
        common = n["drc"] == 0 and not any(
            v["missing_checks"] or not v["signal_annotation"] for v in timing.values()
        )
        basic = common and min(tt["setup_slack_fs"] + tt["hold_slack_fs"]) >= 0
        strict = (
            basic
            and n["antenna"] == 0
            and not any(
                v["limit_violations"]
                or min(v["setup_slack_fs"] + v["hold_slack_fs"]) < 0
                for v in timing.values()
            )
        )
        expect(basic == n["eligible"], "primary qualification")
        d[side + "_primary_eligible"] = int(basic)
        d[side + "_fully_qualified"] = int(strict)


def xlog(r):
    return [
        math.log(int(r["ideal"])) - math.log(int(r["left_tt"])),
        *[
            math.log(int(r[k]))
            for k in ("left_tt", "fpga", "ticks", "depth", "gates", "lut", "adders")
        ],
    ]


def model():
    samples = table(HISTORY / "periods.csv")
    expect(len(samples) == 96, "training sample")
    x = [xlog(r) for r in samples]
    b = [math.log(int(r["right_tt"])) - math.log(int(r["left_tt"])) for r in samples]
    avg = fmean(b)
    mu = [fmean(c) for c in zip(*x, strict=True)]
    sigma = [pstdev(c) for c in zip(*x, strict=True)]

    def standard(row):
        return [(z - m) / s for z, m, s in zip(row, mu, sigma, strict=True)]

    cols = list(zip(*map(standard, x), strict=True))
    # QR of the augmented ridge system, by modified Gram-Schmidt.
    design = [
        list(col) + [2.0 * int(i == j) for j in range(8)] for i, col in enumerate(cols)
    ]
    target = [v - avg for v in b] + [0.0] * 8
    n = len(design)
    a = [[0.0] * n for _ in range(n)]

    def dot(x, y):
        return math.fsum(u * v for u, v in zip(x, y, strict=True))

    for i, c in enumerate(design):
        a[i][i] = math.sqrt(dot(c, c))
        unit = design[i] = [v / a[i][i] for v in c]
        for j in range(i + 1, n):
            a[i][j] = dot(unit, design[j])
            design[j] = [v - a[i][j] * u for v, u in zip(design[j], unit, strict=True)]
    beta = [0.0] * n
    for i in reversed(range(n)):
        beta[i] = (dot(target, design[i]) - dot(a[i], beta)) / a[i][i]

    def adjust(r):
        logratio = avg + dot(beta, standard(xlog(r)))
        return round(r["left_tt"] * math.exp(max(0, logratio)))

    return [avg, *beta], adjust


def second_stage(cohort):
    add_side(cohort, "left")
    data = doc("before-right")
    beta, adjust = model()
    expect(
        data["prior_to"] == "right"
        and max(
            abs(a - float(b)) for a, b in zip(beta, data["model"]["beta"], strict=True)
        )
        < 1e-11,
        "QR coefficient",
    )
    for t, group in cohort.items():
        choices = data["decisions"][t]
        for m, r in group.items():
            pred = r["corrected_fs"] = adjust(r)
            saved = data["features"][t][m]
            expect(
                pred == saved["corrected_fs"]
                and all(r[k] == v for k, v in saved.items())
                and r["left_fully_qualified"] == choices["qualified_left"][m],
                "corrected timing",
            )
        for policy, metric in (("baseline", "left_tt"), ("learned", "corrected_fs")):
            expect(
                choices[policy]
                == sorted(LABELS, key=lambda k, g=group, f=metric: g[k][f]),
                "decision priority",
            )


def exact(group):
    # One bit per method. Test every completion bound with no query ordering.
    estimates = [group[m]["target_fs"] for m in LABELS]
    known = [group[m]["left_tt"] for m in LABELS]
    best = min(estimates)
    sufficient = []
    strict = []
    for mask in range(1, 64):
        decided = [i for i in range(6) if (mask >> i) & 1]
        c = min(estimates[i] for i in decided)
        worst = [estimates[i] if i in decided else known[i] for i in range(6)]
        if c == min(worst):
            sufficient.append(len(decided))
            if sorted(worst)[1] > c + 50000:
                strict.append(len(decided))
    return {
        "minimum": min(sufficient),
        "strict_minimum": min(strict, default=None),
        "lower_bound": max(1, sum(v < best for v in known)),
        "proof_sets": len(sufficient),
        "best_fs": best,
    }


def printed(q):
    with localcontext() as ctx:
        ctx.prec = 45
        return str(
            (Decimal(q.numerator) / Decimal(q.denominator)).quantize(
                Decimal("0.000000001")
            )
        ).replace("0E-9", "0.000000000")


def delta(x, y):
    return Fraction(100 * (x - y), y)


def check_schedule(group, priority, records):
    expect(len(records) == 7, "budget count")
    previous = []
    for n, trial in enumerate(records):
        spend = trial["completed"]
        expect(
            spend[: len(previous)] == previous
            and len(spend) <= n
            and len(spend) == len(set(spend)),
            "queries",
        )
        previous = spend
        if not n:
            expect(
                trial["choice"] == priority[0] and trial["certificate"] is None,
                "zero budget",
            )
            continue
        active = []
        for m in priority:
            if len(active) == n:
                break
            if any(group[j]["target_fs"] <= group[m]["left_tt"] for j in active):
                continue
            active.append(m)
        expect(active == spend, "decision read a different schedule")
        pick = winner(
            {
                m: {"p": group[m]["target_fs"] if m in spend else math.inf}
                for m in LABELS
            },
            "p",
        )
        upper = group[pick]["target_fs"]
        bounds = {m: group[m]["target_fs" if m in spend else "left_tt"] for m in LABELS}
        gap = min(bounds[m] for m in LABELS if m != pick) - upper
        expect(
            trial["choice"] == pick
            and trial["certificate"]
            == {
                "upper_fs": upper,
                "lower_fs": min(bounds.values()),
                "winner": pick,
                "gap_fs": gap,
                "certified": gap >= 0,
                "robust_unique": gap > 50000,
            },
            "bad proof",
        )


def audit_orders(cohort, records, kept):
    source = list(combinations(LABELS, 2))
    views = [s + "_" + k for s in ZONES for k in ("tt", "ff", "ss")]
    metrics = [
        "ticks",
        "depth",
        "lut",
        "fpga",
        "ideal",
        "left_tt",
        "corrected_fs",
        "target_fs",
        *views[1:],
    ]
    evidence = rows("pairs")
    required = [(t, a, b) for t in cohort for a, b in source]
    arms = doc("before-left")["decisions"]
    bins = {"all": [], "reference": [], "challenge": []}
    for row, (t, a, b) in zip(evidence, required, strict=True):
        a0, b0 = cohort[t][a], cohort[t][b]
        expect(
            (row["task"], row["first"], row["second"], row["task_status"])
            == (t, a, b, kept[t]),
            "pair key",
        )
        for k in metrics:
            expect(int(row[k]) == a0[k] - b0[k], "pair delta")
        expect(
            int(row["same_map"]) == (a0["mapped"] == b0["mapped"])
            and int(row["same_rtl"]) == (a0["rtl"] == b0["rtl"]),
            "duplicate identity",
        )
        bins["all"].append((a0, b0))
        for mode in ("challenge", "reference"):
            yes = {a, b} == {arms[t]["comparisons"][mode], "signed"}
            expect(int(row[mode]) == yes, "wrong arm")
            if yes:
                bins[mode].append((a0, b0))
    for mode, cases in bins.items():
        for x, y in combinations(metrics, 2):
            count = records[mode][x + "__" + y]
            trial = Counter(
                (direction(a[x] - b[x]), direction(a[y] - b[y])) for a, b in cases
            )
            tie_x = trial[0, 1] + trial[0, -1]
            tie_y = trial[1, 0] + trial[-1, 0]
            strict = trial[1, 1] + trial[-1, -1] + trial[1, -1] + trial[-1, 1]
            reverse = trial[1, -1] + trial[-1, 1]
            numbers = {
                "strict": strict,
                "tie": len(cases) - strict,
                "pairs": len(cases),
                "reversed": reverse,
                "tie_first_only": tie_x,
                "tie_second_only": tie_y,
                "tie_both": trial[0, 0],
                "sign_disagreements": sum(n for (i, j), n in trial.items() if i != j),
            }
            if y == "target_fs":
                opposite = [
                    (a, b)
                    for a, b in cases
                    if all((a[x] - b[x]) * (a[z] - b[z]) < 0 for z in [y, *views])
                ]
                strong = sum(
                    all(
                        100 * max(a[z], b[z]) > 101 * min(a[z], b[z])
                        for z in [x, *views]
                    )
                    for a, b in opposite
                )
                numbers.update(
                    reversed_all_views=len(opposite),
                    both_over_one_percent_all_views=strong,
                )
            expect(numbers == count, "rank summary " + mode + x + y)


def audit_choices(cohort, records, kept):
    old = doc("before-left")["decisions"]
    new = doc("before-right")["decisions"]
    ratios = {}
    claimed = rows("decisions")
    expect(len(claimed) == 663, "decision inventory")
    for d in claimed:
        k, t = d["rule"], d["task"]
        if k in LABELS:
            pred = k
        elif k in ("learned", "baseline"):
            pred = new[t][k][0]
        else:
            pred = old[t]["pick"][k]
        actual = cohort[t][pred]["target_fs"]
        ideal = min(r["target_fs"] for r in cohort[t].values())
        loss = delta(actual, ideal)
        expect(
            (
                d["chosen"],
                int(d["period_fs"]),
                int(d["best_fs"]),
                int(d["loss_fs"]),
                d["regret_pct"],
                d["task_status"],
            )
            == (pred, actual, ideal, actual - ideal, printed(loss), kept[t]),
            "decision loss",
        )
        ratios.setdefault(k, {})[t] = loss
    expect(
        set(ratios)
        == set(LABELS)
        | {"baseline", "learned", "ideal", "fpga", "depth", "lut", "ticks"},
        "rule inventory",
    )
    for name, table0 in ratios.items():
        expect(table0.keys() == cohort.keys(), "missing choice")
        values = list(table0.values())
        expect(
            records["rules"][name]
            == {
                "best": values.count(0),
                "mean_pct": printed(sum(values) / 51),
                "worst_pct": printed(max(values)),
            },
            "rule score",
        )
    for x, y in (("learned", "baseline"), ("joint", "shared"), ("joint", "signed")):
        data = records["contrasts"][x + "_minus_" + y]
        diff = [ratios[x][t] - ratios[y][t] for t in sorted(cohort)]
        omit = [(sum(diff) - v) / 50 for v in diff]
        den = math.lcm(*(q.denominator for q in diff))
        unit = [q.numerator * (den // q.denominator) for q in diff]
        rng = random.Random(1729)
        resampled = sorted(
            sum(unit[math.floor(51 * rng.random())] for j in range(51))
            for i in range(10000)
        )
        ci = list(map(printed, [Fraction(resampled[k], 51 * den) for k in (249, 9749)]))
        expect(
            {
                "mean_pp": printed(sum(diff) / 51),
                "paired_percentiles_pp": ci,
                "leave_one_out_pp": [printed(min(omit)), printed(max(omit))],
                "better": sum(v < 0 for v in diff),
                "worse": sum(v > 0 for v in diff),
                "equal": diff.count(0),
            }
            == data,
            "paired resampling",
        )


def audit_budgets(cohort, records, kept):
    claims = doc("certificates")
    per_call = rows("budgets")
    expect(set(claims) == set(cohort) and len(per_call) == 714, "proof inventory")
    priorities = doc("before-right")["decisions"]
    counts = [0, 0, 0]
    for t, group in cohort.items():
        correct = exact(group)
        record = claims[t]
        expect(
            correct == record["complete"] and record["task_status"] == kept[t],
            "instance minimum",
        )
        counts[0] += correct["lower_bound"]
        counts[1] += correct["minimum"]
        counts[2] += correct["strict_minimum"] is not None
        for method in ("baseline", "learned"):
            check_schedule(group, priorities[t][method], record["priority"][method])
    expect(
        counts
        == [records[k] for k in ("lower_bound", "minimum_calls", "full_unique_robust")],
        "total minimum",
    )
    for method in ("baseline", "learned"):
        for k in range(7):
            summary = records["budget"][method][k]
            items = [
                r for r in per_call if r["priority"] == method and int(r["budget"]) == k
            ]
            expect([v["task"] for v in items] == list(cohort), "coverage grid")
            loss = []
            calls = certified = separated = 0
            for t, item in zip(cohort, items, strict=True):
                proof = claims[t]["priority"][method][k]
                oracle = claims[t]["complete"]["best_fs"]
                chosen = proof["choice"]
                actual = cohort[t][chosen]["target_fs"]
                l = delta(actual, oracle)
                d = proof["certificate"]
                worst = printed(delta(d["upper_fs"], d["lower_fs"])) if d else ""
                accept = int(d is not None and d["certified"])
                strict = int(d is not None and d["robust_unique"])
                expect(
                    (
                        item["choice"],
                        int(item["period_fs"]),
                        int(item["best_fs"]),
                        item["actual_pct"],
                        item["worst_pct"],
                        int(item["calls"]),
                        int(item["certified"]),
                        int(item["strict"]),
                        item["task_status"],
                    )
                    == (
                        chosen,
                        actual,
                        oracle,
                        printed(l),
                        worst,
                        len(proof["completed"]),
                        accept,
                        strict,
                        kept[t],
                    ),
                    "incorrect budget cost",
                )
                calls += len(proof["completed"])
                certified += accept
                separated += strict
                loss.append(l)
            expect(
                {
                    "additional_budget": k,
                    "calls": calls,
                    "certified": certified,
                    "robust": separated,
                    "mean_pct": printed(sum(loss) / 51),
                    "worst_pct": printed(max(loss)),
                    "best": loss.count(0),
                }
                == summary,
                "budget trajectory",
            )


def final(cohort):
    expected = doc("analysis")
    for name, value in expected["files"].items():
        expect(hashof(BASE / name) == value, "evaluator identity")
    score = doc("scores")
    expect(
        score["analysis_digest"] == hashof(R / "analysis.json")
        and score["device_tested"] is score["authorization"] is False
        and score["right_digest"] == hashof(R / "right.json")
        and score["counterfactual"] is True,
        "scope",
    )
    status = {}
    for t, group in cohort.items():
        good = all(
            row[z + "_primary_eligible"] for row in group.values() for z in ZONES
        )
        strict = all(
            row[z + "_fully_qualified"] for row in group.values() for z in ZONES
        )
        status[t] = (
            "qualified_model"
            if strict
            else "diagnostic_failed_additional"
            if good
            else "diagnostic_failed_primary"
        )
    counts = Counter(status.values())
    result = (
        "diagnostic_failed_primary"
        if counts["diagnostic_failed_primary"]
        else "diagnostic_failed_additional"
        if counts["diagnostic_failed_additional"]
        else "qualified_model"
    )
    expect(
        score["status"] == result
        and score["task_status"] == counts
        and score["diagnostic_only"] == (result != "qualified_model")
        and score["primary_eligible"] == (result != "diagnostic_failed_primary")
        and score["all_qualified"] == (result == "qualified_model"),
        "eligibility",
    )
    ids = [(t, m) for t in cohort for m in LABELS]
    for entry, (t, m) in zip(rows("placements"), ids, strict=True):
        g = cohort[t][m]
        expect(
            (entry["task"], entry["method"], entry["task_status"]) == (t, m, status[t])
            and all(str(v) == entry[k] for k, v in g.items()),
            "placement evidence",
        )
    audit_budgets(cohort, score, status)
    audit_choices(cohort, score, status)
    audit_orders(cohort, score["orders"], status)
    print(
        "Recovered 612 placements, 3213 subsets, 663 choices, 765 pair rows and 714 budget checks"
    )


def checks(through):
    tasks = collation()
    files = (
        ["prepare"]
        + (["left"] if through != "prepare" else [])
        + (["right"] if through == "right" else [])
    )
    prior = ""
    for name in files:
        meta = doc(name + "-run")["manifest"]
        expect(
            meta["conclusion"] == "success" and meta["created_at"] > prior,
            "unexpected chronology",
        )
        prior = meta["updated_at"]
        for path in [name + ".json"] + (
            ["fpga.json", "fpga.csv"] if name == "prepare" else []
        ):
            expect(
                hashof(R / path) == meta["files"]["audit/" + path], "unstable report"
            )
    cohort = first_stage(tasks)
    print(
        "Recovered the disjoint 51-task frame, 306 programs, 918 seeds, 255 choices and both sampling arms"
    )
    if through == "prepare":
        return
    second_stage(cohort)
    print(
        "Recovered the 96-row fitted correction by QR, 306 predictions and both priorities"
    )
    if through == "left":
        return
    add_side(cohort, "right")
    for group in cohort.values():
        for r in group.values():
            r["target_fs"] = max(r["left_tt"], r["right_tt"])
    final(cohort)


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--through", choices=["prepare", "left", "right"], default="right")
    checks(cmd.parse_args().through)
