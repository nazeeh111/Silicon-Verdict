"""Recompute warning, electrical and alias counts independently from the flat table."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import evidence
from rewrite import encoded, hashfile, require

HERE = Path(__file__).resolve().parent
OUT = HERE / "records"
SUM = OUT / "conditions.json"
TABLE = "5ce45e2a0df8c7fcb866379cbe950876cb9115c8645c6eed91f842a831cec538"
RECIPES = "3d923e02bde7e4c3a33893284af2eab711b5eb5f95e6e2616f7a425652d5cd66"
TIME = "8fe8c18ac91b6c17fbf83d1de94b7df793e830796d57d18cf47f38b74eda5386"


def chronology():
    path = OUT / "timeline.json"
    require(hashfile(path) == TIME, "timeline identity")
    times = json.loads(path.read_bytes())
    for phase, meta in zip(("prepare", "left", "right"), times, strict=True):
        receipt = OUT / ("rewrite-" + phase + ".json")
        require(hashfile(receipt) == evidence.PINS[phase], "run hash")
        manifest = json.loads(receipt.read_text())["manifest"]
        require(
            all(
                meta[k] == manifest[k]
                for k in (
                    "created_at",
                    "html_url",
                    "path",
                    "conclusion",
                    "head_sha",
                    "run_attempt",
                )
            )
            and meta["event"] == "workflow_dispatch"
            and meta["head_branch"] == "main"
            and meta["conclusion"] == "success"
            and meta["commit_time"]
            <= meta["created_at"]
            <= meta["run_started_at"]
            < meta["updated_at"],
            "timeline",
        )
    require(
        times[0]["updated_at"] < times[1]["commit_time"] == times[2]["commit_time"]
        and times[1]["head_sha"] == times[2]["head_sha"],
        "wrong acquisition order",
    )
    return times


def run():
    chronology()
    require(
        hashfile(OUT / "commands.json") == RECIPES
        and hashfile(OUT / "observed.json") == TABLE,
        "study identity",
    )
    report = json.loads((OUT / "observed.json").read_bytes())
    with (OUT / "outcomes.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    require(
        len(rows) == len({(r["task"], r["method"]) for r in rows}) == 288
        and hashfile(OUT / "outcomes.csv") == report["outputs"]["outcomes.csv"],
        "flat data",
    )
    summaries = {}
    for n, group in report["groups"].items():
        sample = [r for r in rows if r["cohort"] == n]
        names = sorted({r["task"] for r in sample})
        require(
            set(names) == set(group["per_task"])
            and all(
                int(row["target"]) == max(int(row["left_tt"]), int(row["right_tt"]))
                and row["complete"] == "True"
                and all(row[q + "_issues"] == "[]" for q in ("left", "right"))
                for row in sample
            ),
            "observations",
        )
        warnings = Counter(
            code
            for row in sample
            for q in ("left", "right")
            for code in json.loads(row[q + "_warnings"])
        )
        hit = {}
        for k in names:
            frame = {r["method"]: r for r in sample if r["task"] == k}
            learned = frame["learned"]
            signed = frame["signed"]
            used = group["per_task"][k]["pick"]["mapped_fs"]
            require(
                int(frame[used]["mapped_fs"])
                == min(int(v["mapped_fs"]) for v in frame.values()),
                "ideal choice",
            )
            aliases = learned["rtl"] == signed["rtl"]
            hit[k] = {
                "ideal_flags": sum(int(r["mapped_limits"]) > 0 for r in frame.values()),
                "chosen_flags": int(frame[used]["mapped_limits"]),
                "same_as_signed": aliases,
                "same_as_mapped": learned["rtl"] == frame[used]["rtl"],
                "learned_minus_signed_fs": int(learned["target"])
                - int(signed["target"]),
            }
            if aliases:
                require(learned["target"] == signed["target"], "alias drift")
        summaries[n] = {
            "total": len(sample),
            "flagged_labels": sum(r["ideal_flags"] for r in hit.values()),
            "flagged_winners": sum(r["chosen_flags"] > 0 for r in hit.values()),
            "same_as_signed": sum(r["same_as_signed"] for r in hit.values()),
            "same_as_mapped": sum(r["same_as_mapped"] for r in hit.values()),
            "cleared_tasks": sum(not r["ideal_flags"] for r in hit.values()),
            "orientation_warning_counts": dict(warnings),
            "tasks": hit,
        }
        require(
            summaries[n]["cleared_tasks"]
            == group["all_mapped_and_layout_limits_clear"],
            "ideal coverage",
        )
    return {
        "groups": summaries,
        "source": TABLE,
        "recipes": RECIPES,
        "timeline": TIME,
        "approved": False,
        "physical": False,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    a = cli.parse_args()
    data = run()
    if a.write:
        with SUM.open("xb") as f:
            f.write(encoded(data))
    require(SUM.read_bytes() == encoded(data), "changed conditions")
    for k, row in data["groups"].items():
        print(k, {n: v for n, v in row.items() if n != "tasks"})
