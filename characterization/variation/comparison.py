"""Apply the frozen path criteria with no distributional extrapolation."""

import argparse
import csv
import io
from collections import Counter, defaultdict
from itertools import combinations, product

from manufacturing.records import digest, formatted, require

from . import cohort as c
from . import slices, verify

PAIRS = tuple(combinations(c.NAMES, 2))
RULES = ("setup_period_fs", "propagation_fs")
CHOICES = (*c.NAMES, *RULES)
FORECAST = {"four": "skew", "exchange4": "binary"}
OUT = verify.ROOT / "results.json"
TRIALS = verify.ROOT / "decisions.csv"
TIMES = verify.ROOT / "lanes.csv"


def subtract(a, b):
    return [a[0] - b[1], a[1] - b[0]]


def methods(meta, draw):
    """The delay of a method is the maximum of its two distinct copies."""
    values = defaultdict(list)
    for record, limits in zip(meta["lanes"], draw["intervals_fs"], strict=True):
        require(
            len(limits) == 2
            and all(type(x) is int for x in limits)
            and 0 < limits[0] <= limits[1],
            "interval",
        )
        values[record["method"]].append(limits)
    require(
        set(values) == set(c.NAMES) and all(len(v) == 2 for v in values.values()),
        "copy identity",
    )
    return {k: [max(x) for x in zip(*v, strict=True)] for k, v in values.items()}


def costs(box):
    result = {}
    for name, domain in box.items():
        rivals = [p for k, p in box.items() if k != name]
        best = [min(v) for v in zip(*rivals, strict=True)]
        result[name] = [max(0, n) for n in subtract(domain, best)]
    return result


def relation(box, a, b):
    if box is None:
        return None
    return -1 if box[a][1] < box[b][0] else 1 if box[b][1] < box[a][0] else 0


def contrast(first, second):
    """Two strict comparisons may agree or reverse. Preserve ties and vetoes."""
    result = {}
    for a, b in PAIRS:
        x, y = relation(first, a, b), relation(second, a, b)
        result[f"{a}/{b}"] = (
            "veto"
            if x is None or y is None
            else "overlap"
            if not x or not y
            else "reversal"
            if x != y
            else "same"
        )
    return result


def record(meta, row):
    mode = meta["mode"]
    bets = meta["predictions"]
    selected = {name: name for name in c.NAMES}
    for rule in RULES:
        scores = bets[rule]
        best = [m for m in c.NAMES if scores[m] == min(scores.values())]
        require(len(best) == 1, "no tie rule for static policy")
        selected[rule] = best[0]
    box = methods(meta, row) if row["qualified"] else None
    regret = costs(box) if box else None
    stated = FORECAST[mode]
    predicted = 1 if stated == "skew" else -1
    sign = relation(box, "binary", "skew")
    result = (
        "veto"
        if sign is None
        else "overlap"
        if not sign
        else "supported"
        if sign == predicted
        else "opposite"
    )
    compare = {
        rule: contrast({k: [v, v] for k, v in bets[rule].items()}, box)
        for rule in RULES
    }
    return {
        "limits_fs": box,
        "pair_forecast": result,
        "choice": selected,
        "binary_minus_skew_fs": subtract(box["binary"], box["skew"]) if box else None,
        "cost_fs": {k: regret[v] if regret else None for k, v in selected.items()},
        "comparison": compare,
    }


def join(a, b):
    flags = [a["pair_forecast"], b["pair_forecast"]]
    joint = (
        "opposite"
        if "opposite" in flags
        else "veto"
        if "veto" in flags
        else "overlap"
        if "overlap" in flags
        else "supported"
    )
    costs = {}
    for key in CHOICES:
        left, right = a["cost_fs"][key], b["cost_fs"][key]
        costs[key] = (
            None
            if left is None or right is None
            else [x + y for x, y in zip(left, right, strict=True)]
        )
    return {
        "assignments": {"four": a, "exchange4": b},
        "combined": joint,
        "cost_fs": costs,
        "comparison": contrast(a["limits_fs"], b["limits_fs"]),
    }


def counts(values):
    totals = Counter(values)
    require(
        totals and set(totals) <= {"supported", "opposite", "overlap", "veto"},
        "comparison status",
    )
    return {s: totals[s] for s in ("supported", "opposite", "overlap", "veto")}


def ordered(pairs):
    by_pair = {
        f"{a}/{b}": dict(Counter(z[f"{a}/{b}"] for z in pairs)) for a, b in PAIRS
    }
    result = Counter(x for case in pairs for x in case.values())
    require(sum(result.values()) == 6 * len(pairs), "pair census")
    return {
        "planned": 6 * len(pairs),
        "by_pair": by_pair,
        **{k: result[k] for k in ("reversal", "same", "overlap", "veto")},
    }


def limits(items):
    """Descriptive ranges and aggregate bounds, in femtoseconds, over valid draws."""
    valid = [w for w in items if w is not None]
    return {
        "available": len(valid),
        "missing": len(items) - len(valid),
        "range_fs": [min(v[0] for v in valid), max(v[1] for v in valid)]
        if valid
        else None,
        "sum_fs": [sum(v[i] for v in valid) for i in (0, 1)] if valid else None,
        "forced_positive": sum(x[0] > 0 for x in valid),
        "guaranteed_zero": sum(x[1] == 0 for x in valid),
    }


def summarize(members):
    summaries = {}
    for mode in c.LAYOUTS:
        cases = [r["assignments"][mode] for r in members]
        gaps = [
            z["binary_minus_skew_fs"]
            for z in cases
            if z["binary_minus_skew_fs"] is not None
        ]
        require(
            all(z["choice"] == cases[0]["choice"] for z in cases),
            "prediction changed across draws",
        )
        summaries[mode] = {
            "predicted": FORECAST[mode],
            "choice": cases[0]["choice"],
            "pair": counts(z["pair_forecast"] for z in cases),
            "gap_range_fs": [min(g[0] for g in gaps), max(g[1] for g in gaps)]
            if gaps
            else None,
            "versus": {
                rule: ordered([p["comparison"][rule] for p in cases]) for rule in RULES
            },
            "excess": {
                policy: limits([p["cost_fs"][policy] for p in cases])
                for policy in CHOICES
            },
        }
    return {
        "planned": len(members),
        "assignments": summaries,
        "joint": counts(r["combined"] for r in members),
        "across": ordered([r["comparison"] for r in members]),
        "paired_excess": {
            policy: limits([r["cost_fs"][policy] for r in members])
            for policy in CHOICES
        },
    }


def score(plan, panels):
    levels = {}
    entries = []
    for arm in c.LEVELS:
        profile = plan["selection"]["profiles"][arm]
        levels[arm] = {"probe": profile["name"], "profiles": {}}
        for card in c.MODES:
            seeds = [1013] if card == "nominal" else c.path_draws()
            series = {}
            for mode in c.LAYOUTS:
                panel = panels[f"{mode}/{arm}"]
                require(
                    panel["physical"] is panel["approved"] is False
                    and panel["mode"] == mode
                    and panel["level"] == arm
                    and panel["schedule"] == c.PIN,
                    "unknown panel",
                )
                rows = [r for r in panel["draws"] if r["card"] == card]
                require(
                    [(r["index"], r["seed"]) for r in rows] == list(enumerate(seeds)),
                    "pairing",
                )
                series[mode] = rows
            group = []
            for i, seed in enumerate(seeds):
                pair = [
                    record(plan["panels"][f"{mode}/{arm}"], series[mode][i])
                    for mode in c.LAYOUTS
                ]
                row = {
                    "level": arm,
                    "name": profile["name"],
                    "model": card,
                    "index": i,
                    "seed": seed,
                    **join(*pair),
                }
                entries.append(row)
                group.append(row)
            levels[arm]["profiles"][card] = summarize(group)
    require(len(entries) == 147, "draw census")
    total = counts(r["combined"] for r in entries if r["level"] == "b")
    vetoes = {k: p["vetoes"] for k, p in panels.items()}
    decision = (
        "refuted"
        if total["opposite"]
        else "met"
        if total["supported"] == 49
        and not any(vetoes[k] for k in ("four/b", "exchange4/b"))
        else "unresolved"
    )
    return {
        "levels": levels,
        "largest": {"decision": decision, **total},
        "simulations": sum(p["simulations"] for p in panels.values()),
        "rows": sum(p["rows"] for p in panels.values()),
        "vetoed_calls": vetoes,
        "max_step_disagreement_fs": max(
            x["largest_setting_difference_fs"]
            for p in panels.values()
            for x in p["draws"]
        ),
        "pairs": len(entries),
        "evidence": "simulated_path_slices",
        "physical": False,
        "approved": False,
        "training_admission": False,
        "schedule": c.PIN,
        "index": verify.PIN,
        "schema": "sv-variation-comparison-1",
    }, entries


def decision_table(entries):
    buf = io.StringIO()
    f = csv.writer(buf, lineterminator="\n")
    f.writerow(
        [
            "evidence",
            "level",
            "probe",
            "card",
            "index",
            "seed",
            "pair_test",
            "reversed",
            "overlap",
            "veto",
            "policy",
            "original_choice",
            "exchanged_choice",
            "total_excess_min_fs",
            "total_excess_max_fs",
        ]
    )
    for row, k in product(entries, CHOICES):
        flags = Counter(row["comparison"].values())
        f.writerow(
            [
                "simulation",
                row["level"],
                row["name"],
                row["model"],
                row["index"],
                row["seed"],
                row["combined"],
                flags["reversal"],
                flags["overlap"],
                flags["veto"],
                k,
                *(row["assignments"][m]["choice"][k] for m in c.LAYOUTS),
                *(row["cost_fs"][k] or ["", ""]),
            ]
        )
    return buf.getvalue().encode()


def lane_table(plan, panels):
    buf = io.StringIO()
    out = csv.writer(buf, lineterminator="\n")
    out.writerow(
        [
            "evidence",
            "assignment",
            "level",
            "probe",
            "card",
            "index",
            "seed",
            "qualified",
            "lane",
            "method",
            *RULES,
            "observed_lo_fs",
            "observed_hi_fs",
            "run",
            "archive_commit",
        ]
    )
    for mode, level in product(c.LAYOUTS, c.LEVELS):
        key = f"{mode}/{level}"
        original = plan["panels"][key]
        source = panels[key]
        for item in source["draws"]:
            for site, pair in zip(original["lanes"], item["intervals_fs"], strict=True):
                out.writerow(
                    [
                        "simulation",
                        mode,
                        level,
                        plan["selection"]["profiles"][level]["name"],
                        item["card"],
                        item["index"],
                        item["seed"],
                        item["qualified"],
                        site["lane"],
                        site["method"],
                        *(site[k] for k in RULES),
                        *pair,
                        source["run"],
                        source["archive"],
                    ]
                )
    return buf.getvalue().encode()


def main(record):
    plan = slices.read()
    panels = verify.read()
    report, entries = score(plan, panels)
    for file, data in (
        (OUT, formatted(report)),
        (TRIALS, decision_table(entries)),
        (TIMES, lane_table(plan, panels)),
    ):
        if record:
            with file.open("xb") as stream:
                stream.write(data)
        require(file.read_bytes() == data, "table changed")
        print(file.name, digest(data))
    for k, level in report["levels"].items():
        for card, p in level["profiles"].items():
            print(k, card, p["joint"], p["across"]["reversal"], p["across"]["overlap"])
    print("PRIMARY", report["largest"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    main(cli.parse_args().record)
