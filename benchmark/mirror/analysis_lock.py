"""Separate publication record for scoring, without rewriting the first forecast."""

import argparse
import json
from pathlib import Path

import binding
import programs as p

KEY = "analysis.json"
RECORD = p.DATA / KEY
FILES = (
    "score.py",
    "budget.py",
    "analysis_lock.py",
    "test_score.py",
    "test_budget.py",
    "plan.md",
    "certificate.md",
    "predict.py",
    "binding.py",
    "records/before-left.json",
    "records/before-right.json",
)


def record():
    return p.encoded(
        {
            "schema": "mirror-analysis-1",
            "prior_to": "right",
            "evidence": "timing_models",
            "cost": "max(TT_left,TT_right)",
            "authorized": False,
            "files": {name: p.hashfile(p.BASE / name) for name in FILES},
        }
    )


def check(history=False, fetch=False):
    data = record()
    p.require(
        data == RECORD.read_bytes(), "post-commit change to evaluator or forecast"
    )
    if history or fetch:
        m = json.loads((p.DATA / "right-run.json").read_bytes())
        doc = binding.links("right", m)
        head = doc["head_sha"]
        if fetch:
            binding.git("fetch", "--no-tags", binding.URL + ".git", head)
        p.require(
            binding.git("show", head + ":benchmark/mirror/records/" + KEY) == data,
            "different analysis at dispatch",
        )
        for name in FILES:
            blob = binding.git("show", head + ":benchmark/mirror/" + name)
            p.require(
                blob == (p.BASE / name).read_bytes(),
                "evaluator differs from dispatched revision",
            )
    return binding.sha(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    cohort = parser.add_mutually_exclusive_group()
    cohort.add_argument("--out", type=Path)
    cohort.add_argument("--history", action="store_true")
    cohort.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.out:
        import predict

        predict.verify_before("right")
        v = record()
        with args.out.open("xb") as f:
            f.write(v)
        print(binding.sha(v))
    else:
        print(check(args.history, args.fetch))
