"""Replay frozen and order-free policies. Schedulers get only their observed prefixes."""

import argparse
import hashlib
import itertools
import json
from collections import Counter
from fractions import Fraction as Q

import design as d
import freeze

M = d.METHODS
S = d.SEEDS
PRE = "5aa67661ea35e3a24416f3e0e023ff112d8ed422"
PIN = "ed4385a03ddfff1e06aa920749fea8e41e44bf5e047a13e28191ed2b2deefe0f"
TASKS = ("reference", "challenge")
POLICIES = (
    "direct",
    "fold",
    "lut",
    "depth",
    "residual",
    "residual_seed",
    "racing",
    "fixed",
)
LIMITS = (0, 20100)
HELD = d.HERE / "held.json.z"
TRACES = d.HERE / "paths.json.z"
REPORT = d.HERE / "results.json"
need = d.need


def choice(data):
    complete = [m for m in M if len(data[m]) == len(S)]
    if complete:
        return min(complete, key=lambda m: max(data[m].values()))
    return None


def order(rule, frozen, name):
    base = "direct" if rule in ("racing", "fixed") else rule
    designs = frozen["panels"][name]["order"][base]
    orderings = (
        frozen["seed_order"] if rule == "residual_seed" else {m: list(S) for m in M}
    )
    return designs, orderings


def policy(rule, names, orders, limit):
    """Yield queries instead of accepting a cost table."""
    known = {m: {} for m in M}
    incumbent = None
    q = Q(1_000_000 + limit, 1_000_000)
    if rule == "racing":
        while True:
            low = {m: max(known[m].values(), default=Q(0)) for m in M}
            if incumbent and max(known[incumbent].values()) <= q * min(low.values()):
                return incumbent
            design = min(M, key=low.get)
            next_seed = next(s for s in S if s not in known[design])
            known[design][next_seed] = yield design, next_seed
            incumbent = choice(known)
    for m in names:
        for seed in orders[m]:
            measured = yield m, seed
            known[m][seed] = measured
            # The last job always completes a design and can improve the incumbent.
            if (
                incumbent
                and rule != "fixed"
                and q * measured >= max(known[incumbent].values())
            ):
                break
        if len(known[m]) == len(S) and (
            not incumbent or max(known[m].values()) < max(known[incumbent].values())
        ):
            incumbent = m
    return incumbent


def simulate(row, name, frozen, rule, excess):
    names, seeds = order(rule, frozen, name)
    generation = policy(rule, names, seeds, excess)
    history = []
    request = next(generation)
    while True:
        m, s = request
        value = row[m][S.index(s)]
        history.append([m, s, str(value)])
        try:
            request = generation.send(value)
        except StopIteration as end:
            selected = end.value
            break
    maxima = {m: max(row[m]) for m in M}
    best = min(maxima.values())
    first = history[0][0]
    loss = maxima[selected] / best - 1
    need(loss <= Q(excess, 10**6), "uncertified design")
    need(
        6 <= len(history) <= 12
        and len({(m, s) for m, s, _ in history}) == len(history),
        "job count",
    )
    return {
        "task": name,
        "policy": rule,
        "limit_ppm": excess,
        "selected": selected,
        "transcript": history,
        "first_choice": first,
        "first_excess": str(maxima[first] / best - 1),
        "achieved_excess": str(loss),
        "hindsight_gap": len(history) - 6,
    }


def metrics(records):
    n = len(records)
    counts = [len(r["transcript"]) for r in records]
    result = {
        "tasks": n,
        "jobs": sum(counts),
        "gap_to_hindsight": sum(counts) - n * 6,
        "fewest_jobs": min(counts),
        "most_jobs": max(counts),
        "jobs_histogram": {str(k): v for k, v in sorted(Counter(counts).items())},
    }
    for k in ("first_excess", "achieved_excess"):
        values = [Q(r[k]) for r in records]
        result[k] = {
            "positive": sum(x > 0 for x in values),
            "mean_ppb": round(10**9 * sum(values) / n),
            "max_ppb": round(10**9 * max(values)),
        }
    return result


def compare(group):
    stats = {m: metrics(group[m]) for m in POLICIES}
    for name in ("residual_seed", "residual"):
        diff = {}
        for baseline in POLICIES:
            if baseline == name:
                continue
            delta = [
                len(x["transcript"]) - len(y["transcript"])
                for x, y in zip(group[name], group[baseline], strict=True)
            ]
            remove = [Q(sum(delta) - v, len(delta) - 1) for v in delta]
            diff[baseline] = {
                "jobs_difference": sum(delta),
                "fewer": sum(v < 0 for v in delta),
                "same": delta.count(0),
                "more": sum(v > 0 for v in delta),
                "leave_one_out_range": [str(min(remove)), str(max(remove))],
                "leave_one_out_means": [str(v) for v in remove],
            }
        stats[name]["minus"] = diff
    return stats


def reversal(labels, mapped, table):
    out = {}
    for measure in ("lut", "carry", "depth"):
        n = Counter()
        for name in labels:
            for a, b in itertools.combinations(M, 2):
                proxy = mapped[name][a][measure] - mapped[name][b][measure]
                observed = max(table[name][a]) - max(table[name][b])
                k = (
                    "tie"
                    if not proxy * observed
                    else "agreement"
                    if proxy * observed > 0
                    else "reversal"
                )
                n[k] += 1
        out[measure] = {k: n[k] for k in ("tie", "agreement", "reversal")}
    return out


def results():
    need(d.sha(freeze.CHOICES.read_bytes()) == PIN, "changed prediction")
    frozen = json.loads(freeze.CHOICES.read_bytes())
    sample = freeze.split(frozen["map"])
    need(
        frozen["split"]
        == {k: [freeze.key(pair) for pair in v] for k, v in sample.items()},
        "held split",
    )
    held = freeze.read(HELD)
    table = freeze.prices(
        sample["reference"] + sample["challenge"], held, frozen["map"]
    )
    panels = {}
    decisions = []
    for split in TASKS:
        labels = frozen["split"][split]
        panels[split] = {"proxies": reversal(labels, frozen["map"], table)}
        for margin in LIMITS:
            group = {
                policy: [
                    simulate(table[label], label, frozen, policy, margin)
                    for label in labels
                ]
                for policy in POLICIES
            }
            decisions.extend(row for bank in group.values() for row in bank)
            panels[split][str(margin)] = compare(group)
    report = {
        "plan": d.PIN,
        "forecast": PRE,
        "forecast_sha256": PIN,
        "held_reports_sha256": d.sha(HELD.read_bytes()),
        "query_paths_sha256": hashlib.sha256(d.encode(decisions)).hexdigest(),
        "timing_source": "nextpnr-ice40 UP5K SG48 timing estimates",
        "holdout_routes_run": len(held),
        "all_launch_names_samples": all(
            r["start"].startswith("samples_") for r in held.values()
        ),
        "holdout_sum_tool_ms": sum(r["elapsed_ms"] for r in held.values()),
        "device_measurements": 0,
        "counts_are_counterfactual": True,
        "panels": panels,
    }
    return report, decisions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true")
    args = parser.parse_args()
    if args.capture:
        pairs = freeze.approved()
        freeze.package(HELD, freeze.pack_runs(pairs), True)
    report, paths = results()
    freeze.package(TRACES, paths, args.capture)
    freeze.put(REPORT, d.encode(report), args.capture)
    print(len(paths), "policy transcripts.", report["query_paths_sha256"])
    for split, tab in report["panels"].items():
        print(split, tab["proxies"])
        for margin in LIMITS:
            rows = tab[str(margin)]
            for k in POLICIES:
                r = rows[k]
                print(
                    k,
                    margin,
                    r["jobs"],
                    r["first_excess"]["mean_ppb"],
                    r["achieved_excess"]["mean_ppb"],
                    r["achieved_excess"]["max_ppb"],
                )
        print(
            "Residual with seed order minus depth",
            tab["20100"]["residual_seed"]["minus"]["depth"],
        )


if __name__ == "__main__":
    main()
