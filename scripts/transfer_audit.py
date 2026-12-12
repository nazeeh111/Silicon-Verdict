"""Reproduce the recorded SV2 decisions and inspect seed and sampling sensitivity.

These extra pair summaries are descriptive. They were written after the 24-task
test and cannot be used as pre-registered primary endpoints.
"""
import argparse
import json
from pathlib import Path
from shutil import copyfile
from itertools import combinations
from statistics import mean, median

from choice import dump
from designs import METHODS, SEEDS, TASKS, group, render, sample, sha
from report import compare, METRICS
from screen import read, write
from transfer import frame, score

REF = Path("data/transfer")
FREEZE = "13f456666c75af9ff0484e1eef438f79b3f2d3c5"
BUILD = Path("build/transfer-audit")


def verify_ref(source):
    manifest = json.loads((REF / "receipt.json").read_bytes())
    if (manifest["head_sha"] != FREEZE or manifest["conclusion"] != "success"
            or len(manifest["files"]) != 5):
        raise ValueError("run mismatch")
    for name in ("features.csv", "freeze.json", "regret.csv", "summary.json", "routes.csv"):
        if sha((source/name).read_bytes()) != manifest["files"]["audit/transfer/data/"+name]:
            raise ValueError("SV2 source differs at " + name)


def table(path):
    rows = read(path)
    tasks = frame()
    expected = [(task, method) for task in tasks for method in METHODS]
    if [(r["task"], r["method"]) for r in rows] != expected:
        raise ValueError("missing, duplicated or reordered design")
    grouped = {t: {} for t in tasks}
    if TASKS.keys() & tasks.keys():
        raise ValueError("frame already installed")
    TASKS.update(tasks)
    try:
        for r in rows:
            t, m = r["task"], r["method"]
            if (r["sat"] != "pass" or r["rtl_sha256"] != sha(render(t, m).encode())
                    or r["source"] != group(m) or int(r["sampled"]) != int(m == sample(t))):
                raise ValueError("task or draw mismatch")
            for k in (*METRICS, *(f"seed_{s}_ps" for s in SEEDS)):
                r[k] = int(r[k])
                if r[k] <= 0:
                    raise ValueError("invalid metric")
            if r["route_ps"] != median(r[f"seed_{s}_ps"] for s in SEEDS):
                raise ValueError("invalid median")
            grouped[t][m] = r
    finally:
        for t in tasks:
            del TASKS[t]
    return grouped


def sensitivity(groups):
    predictions = json.loads((REF / "freeze.json").read_text())["tasks"]
    pairwise = []
    policy_seed = []
    for task, g in groups.items():
        for a, b in combinations(METHODS, 2):
            diff = [g[a][f"seed_{s}_ps"] - g[b][f"seed_{s}_ps"] for s in SEEDS]
            pairwise.append(dict(task=task, a=a, b=b, sampled=int(a=="direct" and sample(task)==b),
                                 **{"delta_"+k:g[a][k]-g[b][k] for k in METRICS},
                                 seed_stable=int(min(diff)>0 or max(diff)<0),
                                 min_delta_ps=min(diff), max_delta_ps=max(diff)))
        for rule, choice in predictions[task]["picks"].items():
            for seed in SEEDS:
                key = f"seed_{seed}_ps"
                best = min(r[key] for r in g.values())
                regret = g[choice][key]/best - 1
                policy_seed.append(dict(task=task, rule=rule, method=choice, seed=seed,
                                        period_ps=g[choice][key], best_ps=best, regret=round(regret,9)))
    summary = {"evidence":"fpga_route_estimate", "role":"post_hoc_sensitivity",
               "median_pairs":{}, "seed_regret":{}}
    for label, pairs in (("all",pairwise), ("sampled",[p for p in pairwise if p["sampled"]]),
                         ("direct",[p for p in pairwise if p["a"]=="direct"])):
        summary["median_pairs"][label] = {x+"_vs_"+y:compare(pairs,x,y)
                                           for x,y in combinations(METRICS, 2)}
    for rule in sorted({r["rule"] for r in policy_seed}):
        summary["seed_regret"][rule] = {
            str(s):round(mean(r["regret"] for r in policy_seed if r["seed"]==s and r["rule"]==rule),8)
            for s in SEEDS}
    return summary, pairwise, policy_seed


def audit(folder=REF):
    verify_ref(folder)
    BUILD.mkdir(exist_ok=True, parents=True)
    for name in ("features.csv", "freeze.json", "routes.csv"):
        copyfile(folder/name, BUILD/name)
    score(BUILD)
    verify_ref(BUILD)
    summary, pairs, seeds = sensitivity(table(folder/"routes.csv"))
    write(BUILD/"pairs.csv", pairs)
    write(BUILD/"seed_regret.csv", seeds)
    (BUILD/"sensitivity.json").write_bytes(dump(summary))
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--source", type=Path, default=REF)
    p.add_argument("--write", action="store_true", help="refresh supplementary sensitivity only")
    args = p.parse_args()
    result = audit(args.source)
    if args.write:
        copyfile(BUILD/"sensitivity.json", REF/"sensitivity.json")
    if (REF/"sensitivity.json").read_bytes() != dump(result):
        raise SystemExit("derived sensitivity changed")
    print("SV2 verified", result["median_pairs"]["sampled"])
