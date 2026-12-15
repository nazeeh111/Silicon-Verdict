"""Evaluate the predeclared retry in a separate table, keeping every original byte."""

import argparse
import json
from fractions import Fraction
from statistics import mean

import acquisition as act
import control
import judgment
import repeat
from generate import encoded, hashfile, require, sha

from benchmark.budget import study

ROOT = repeat.AUDIT
SUMMARY = ROOT / "sensitivity.json"
FRAME = ROOT / "complete.csv"


def describe(row, old):
    task, method = repeat.KEY
    require(
        old.get("right_failure", {}).get("missing") is True
        and old.get("right") is None
        and old.get("target") is None,
        "no missing side",
    )

    def find(phase):
        doc = json.loads((repeat.ROOT / (phase + ".json")).read_bytes())
        (r,) = [k for k in doc["panel"] if (k["task"], k["method"]) == (task, method)]
        return r

    before = find("prepare")
    (entry,) = [
        q["row"]
        for q in json.loads((repeat.ROOT / "fpga.json").read_bytes())["trials"]
        if q["row"]["rtl_sha256"] == before["rtl"]
        and q["row"]["task"] == task
        and q["row"]["method"] == method
    ]
    actual = judgment.describe(before, entry, {"left": find("left"), "right": row})
    require(
        actual["right"] is not None
        and actual["target"] == max(actual["left"], actual["right"])
        and all(
            v == actual[k]
            for k, v in old.items()
            if not k.startswith("right") and k != "target"
        ),
        "not a single qualified recovery",
    )
    return actual


def contrast(items, first, second):
    a, b = ["pair_" + name for name in (first, second)]
    changed = []
    vals = []
    periods = []
    for r in items:
        u, v = [r["decisions"][k] for k in (a, b)]
        d = u["target_fs"] - v["target_fs"]
        if u["rtl"] != v["rtl"]:
            changed.append(r["task"])
        vals.append(100 * Fraction(d, r["best_fs"]))
        periods.append(d)
    return {
        "first": a,
        "second": b,
        "different_rtl": changed,
        "wins": sum(x < 0 for x in vals),
        "ties": vals.count(0),
        "losses": sum(x > 0 for x in vals),
        "mean_pp": float(mean(vals)),
        "total_delta_fs": sum(periods),
        "mean_period_delta_fs": float(mean(periods)),
        "largest_excess_fs": max(periods),
        "max_saving_fs": -min(periods),
    }


def compute(raw=False, fetch=False):
    proof = repeat.read(raw, fetch)
    frames, ledger = control.verify()
    groups = {}
    forecasts = {}
    versions = {}
    aliases = {}
    for side in act.g.SLABS:
        g, p, r, a = study.inspect(
            side, frames, ledger, study.PHASES, False, False, False
        )
        groups.update(g)
        forecasts.update(p)
        versions[side] = r
        aliases[side] = a
    first, csv = study.summary(frames, ledger, groups, forecasts, versions, aliases)
    require(
        sha(encoded(first)) == hashfile(study.OUTCOME) == repeat.HOLDOUT
        and csv == (act.g.TARGET / "outcomes.csv").read_bytes()
        and first["results"]["complete"] == 87,
        "original census changed",
    )
    key, name = repeat.KEY
    previous = groups[key][name]
    groups[key][name] = describe(proof, previous)
    full, frame = study.summary(frames, ledger, groups, forecasts, versions, aliases)
    initial = first["results"]
    result = full["results"]
    require(
        result["complete"] == result["n"] == 88 and len(result["tasks"]) == 88,
        "incomplete follow-up",
    )
    old_key = None
    for x, y in zip(initial["tasks"], result["tasks"], strict=True):
        require(x["task"] == y["task"], "different task")
        if y["task"] != key:
            require(x == y, "affected a different task")
            continue
        old_key = x
        require(
            not x["complete"]
            and y["complete"]
            and y["best_fs"] == x["best_fs"] < previous["left"]
            and all(
                y["decisions"][k]["selected"] == v["selected"]
                for k, v in x["decisions"].items()
            ),
            "changed policy or prior cost bound",
        )
    require(old_key is not None, "no comparison")
    report = {
        "schema": "sv-budget-repeat-sensitivity-1",
        "evidence": "simulated_asic_layout",
        "physical": False,
        "approved": False,
        "original": repeat.HOLDOUT,
        "original_csv": sha(csv),
        "original_complete": 87,
        "deadline_seconds": 2400,
        "rerouted": repeat.PIN,
        "plan": hashfile(repeat.ROOT.parents[1] / "repeat.md"),
        "case": {
            "task": key,
            "label": name,
            "left_fs": previous["left"],
            "right_fs": groups[key][name]["right"],
            "best_fs": old_key["best_fs"],
        },
        "csv": sha(frame),
        "results": result,
        "extra": {
            k: contrast(result["tasks"], "learned", k)
            for k in ("conventional", "analytic", "digits", "binary", "skew")
        },
    }
    return report, frame


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("record", "raw", "fetch"):
        parser.add_argument("--" + option, action="store_true")
    args = parser.parse_args()
    s, c = compute(args.raw or args.fetch, args.fetch)
    for file, buf in ((SUMMARY, encoded(s)), (FRAME, c)):
        if args.record:
            with file.open("xb") as f:
                f.write(buf)
        require(file.read_bytes() == buf, "changed repeat")
    print("Recovered", s["case"])
    print("Sensitivity", s["extra"]["conventional"])
    print(
        "Strong comparisons",
        {
            k: v["complete_cases"]["mean_pct"]
            for k, v in s["results"]["policies"].items()
        },
    )
