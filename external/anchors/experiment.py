"""Two separate public measurements reads with a mandatory commitment in between."""

import argparse
import json
import subprocess

from . import data as d
from .policy import issue

PHASE_FILES = (
    "external/anchors/__init__.py",
    "external/anchors/plan.md",
    "external/anchors/data.py",
    "external/anchors/policy.py",
    "external/anchors/score.py",
    "external/anchors/experiment.py",
    "external/anchors/test_anchors.py",
    ".github/workflows/anchors.yml",
)


def snapshot():
    d.check_files()
    return d.content(
        {name: d.digest((d.BASE / name).read_bytes()) for name in PHASE_FILES}
    )


def git(*cmd):
    return subprocess.check_output(["git", *cmd], cwd=d.BASE)


def committed(paths):
    for path in paths:
        rel = path.relative_to(d.BASE).as_posix()
        d.require(
            git("show", "HEAD:" + rel) == path.read_bytes(), "commit first " + rel
        )


def expected():
    d.require(
        snapshot() == (d.DATA / "inputs.json").read_bytes(), "changed first-stage lock"
    )
    blob = (d.DATA / "fit.csv").read_bytes()
    results = issue(blob)
    for name, calculated in results.items():
        d.require(
            (d.DATA / name).read_bytes() == calculated, "prediction mismatch " + name
        )
    return results


def save_or_verify(results, save):
    if save:
        for name in results:
            d.require(not (d.DATA / name).exists(), "do not overwrite " + name)
    for name, blob in results.items():
        path = d.DATA / name
        if save:
            with path.open("xb") as out:
                out.write(blob)
        d.require(path.read_bytes() == blob, "reproduction mismatch " + name)
        print(name, d.digest(blob))


def run(stage, save=False):
    if stage == "seal":
        save_or_verify({"inputs.json": snapshot()}, save)
        return
    d.require(
        snapshot() == (d.DATA / "inputs.json").read_bytes(), "changed code or plan"
    )
    if stage in ("collect", "assess"):
        committed([d.BASE / f for f in PHASE_FILES] + [d.DATA / "inputs.json"])
        head = git("rev-parse", "HEAD").decode().strip()
        print("Source", head, "Lock", d.digest(snapshot()), flush=True)
        if stage == "collect":
            blob = d.acquire("fit")
            data = issue(blob)
            d.record(blob, "fit.csv")
            print("Choice commitment", d.digest(data["choices.csv"]))
            return
        locked = expected()
        committed([d.DATA / n for n in ["fit.csv", *locked]])
        print("Before assessment", d.digest(locked["choices.csv"]), flush=True)
        d.record(d.acquire("assessment"), "assessment.csv")
        return
    if stage == "issue":
        results = issue((d.DATA / "fit.csv").read_bytes())
        save_or_verify(results, save)
        print(results["issue.json"].decode())
        return
    if stage == "evaluate":
        from .score import score

        forecast = expected()
        results = score(
            (d.DATA / "fit.csv").read_bytes(),
            forecast,
            (d.DATA / "assessment.csv").read_bytes(),
        )
        save_or_verify(results, save)
        print("Assessment", json.loads(results["results.json"])["primary"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("seal", "collect", "issue", "assess", "evaluate"))
    p.add_argument(
        "--save",
        action="store_true",
        help="create missing release files in a new phase, never overwrite",
    )
    args = p.parse_args()
    if args.save and args.stage in ("collect", "assess"):
        p.error("workflow collection writes only under build")
    run(args.stage, args.save)
