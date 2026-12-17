"""Verify that the two recorded jobs belong to the published code and decisions."""

import argparse
import json
import subprocess
from datetime import datetime
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "external/anchors/records"
FIRST = "91c8263723a746ac1a8f5cb766e4b0820ca828a9"
ISSUE = "61b51d694d0f79b3f40afbef928bb276e75ed89d"
STAGES = {
    "collect": (
        "b01e1e79afd7cb0d609e5473e46ce5bea70b7c32",
        49979014597,
        154055329869,
        17082091477,
        "6e780313541e42d1380e1bb4e15bcd67ffb50a3c339f69e61975451f66fa496a",
        "fit",
        1290,
        "979b96e1a0bddda9c88bccf0eb4df13dc96c1e5f9b0630c238150176cea0e642",
    ),
    "assess": (
        ISSUE,
        49980251545,
        154059366051,
        17082367077,
        "2cb4cc0e83574e80333a5d5f38445ebec7dfcfc4bda6117f5a8806bcdef7ee35",
        "assessment",
        1020,
        "3269795fca59fa89bbce59ecf4459557d058b5cd8de87aa199f0156663676fee",
    ),
}
CHOICE = "c1c2d00ea53529728dc5f5b6e2bd7a6e4f5796739e9a3f302763133e06fdfcb8"
SOURCE = "6781279d3059381d4b0554371f9a17cd08f158bc87cb2821aadfcde78c29ad8f"


def check(ok, why):
    if not ok:
        raise ValueError("release history: " + why)


def digest(blob):
    return sha256(blob).hexdigest()


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ROOT)


def snapshot(phase, meta, rec):
    pin, run, job, artifact, blob, name, count, h = STAGES[phase]
    check(
        meta["id"] == rec["run"] == run
        and meta["path"] == rec["workflow"] == ".github/workflows/anchors.yml"
        and meta["run_attempt"] == 1
        and meta["head_sha"] == rec["source"] == pin
        and meta["head_branch"] == "main"
        and meta["event"] == "workflow_dispatch"
        and meta["html_url"]
        == f"https://github.com/nazeeh111/Silicon-Verdict/actions/runs/{run}"
        and meta["conclusion"] == "success"
        and meta["workflow_id"] == 457464465,
        "workflow",
    )
    item = rec["download"]
    check(
        item["id"] == artifact
        and item["sha256"] == blob
        and item["name"] == f"external-darus-{phase}-{pin}"
        and item["bytes"] > 0
        and rec["job"] == job
        and rec["stage"] == phase
        and rec["rows"] == count
        and rec["csv_sha256"] == h
        and rec["project_hardware"] is False
        and rec["issue_sha256"] == CHOICE
        and rec["input_sha256"] == SOURCE,
        "job binding",
    )
    lines = (DATA / (name + ".csv")).read_bytes()
    check(
        digest(lines) == h and len(lines.splitlines()) == count + 1, "measurement bytes"
    )
    t = [
        datetime.fromisoformat(x)
        for x in (
            meta["created_at"],
            meta["run_started_at"],
            item["created_at"],
            meta["updated_at"],
        )
    ]
    check(
        all(a.utcoffset().total_seconds() == 0 for a in t) and sorted(t) == t,
        "time order",
    )
    return t[0], t[-1]


def verify(history=False):
    check(
        digest((DATA / "inputs.json").read_bytes()) == SOURCE
        and digest((DATA / "choices.csv").read_bytes()) == CHOICE,
        "changed inputs or decisions",
    )
    times = {
        phase: snapshot(
            phase,
            *[
                json.loads((DATA / f"{phase}-{suffix}.json").read_bytes())
                for suffix in ("run", "receipt")
            ],
        )
        for phase in STAGES
    }
    check(
        times["collect"][1] < times["assess"][0],
        "overlapping collection and assessment",
    )
    files = json.loads((DATA / "inputs.json").read_bytes())
    for name, h in files.items():
        check(digest((ROOT / name).read_bytes()) == h, "changed source " + name)
    if history:
        source = STAGES["collect"][0]
        for a, b in ((FIRST, source), (source, ISSUE), (ISSUE, "HEAD")):
            git("merge-base", "--is-ancestor", a, b)
        pinned = ["external/anchors/records/inputs.json", *files]
        for rev in (FIRST, source, ISSUE):
            for name in pinned:
                check(
                    git("show", rev + ":" + name) == (ROOT / name).read_bytes(),
                    "input " + name,
                )
        for item in (
            "choices.csv",
            "objectives.csv",
            "fit.csv",
            "collect-receipt.json",
            "collect-run.json",
            "issue.json",
        ):
            check(
                git("show", ISSUE + ":external/anchors/records/" + item)
                == (DATA / item).read_bytes(),
                "issued table " + item,
            )
        for rev in (FIRST, source, ISSUE):
            paths = (
                git(
                    "ls-tree",
                    "-r",
                    "--name-only",
                    rev,
                    "--",
                    "external/anchors/records",
                )
                .decode()
                .splitlines()
            )
            missing = ["assessment.csv", "results.json", "assess-receipt.json"]
            if rev != ISSUE:
                missing.extend(
                    ["choices.csv", "fit.csv", "objectives.csv", "issue.json"]
                )
            check(
                all(
                    "external/anchors/records/" + item not in paths for item in missing
                ),
                "premature analysis record",
            )
    print(
        "Two public workflows bound to the same 12,240 choices. Separate external data.",
        "Git history checked."
        if history
        else "Use --history with the complete repository.",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--history", action="store_true")
    verify(p.parse_args().history)
