"""Public two-stage replay. No path from an unissued forecast to assessment."""

import argparse
import json
import os
import re
import subprocess

from . import data as d
from .policy import issue
from .score import grade

FILES = (
    ".github/workflows/darus.yml",
    "external/anchors/data.py",
    "external/anchors/records/fit.csv",
    "external/darus/source.py",
    "external/darus/data/files.json",
    "external/darus/inputs.json",
    "external/darus/data/fit.csv",
    *(
        "external/shortlist/" + p
        for p in (
            "__init__.py",
            "plan.md",
            "data.py",
            "experiment.py",
            "policy.py",
            "score.py",
            "test_shortlist.py",
        )
    ),
)


def git(*cmd):
    return subprocess.check_output(["git", *cmd], cwd=d.BASE)


def committed(paths):
    for name in paths:
        d.need(
            git("show", "HEAD:" + name) == (d.BASE / name).read_bytes(),
            "uncommitted file " + name,
        )


def seal():
    return d.pretty({p: d.digest((d.BASE / p).read_bytes()) for p in FILES})


def store(out, write):
    if write:
        d.RECORDS.mkdir(parents=True, exist_ok=True)
        d.need(not any((d.RECORDS / p).exists() for p in out), "would overwrite")
    for p, blob in out.items():
        path = d.RECORDS / p
        if write:
            with path.open("xb") as dest:
                dest.write(blob)
        d.need(path.read_bytes() == blob, "content mismatch " + p)
        print(p, d.digest(blob))


def checked():
    locked = issue((d.RECORDS / "fit.csv").read_bytes())
    store(locked[0], False)
    return locked


PLAN = "e2c5f5154428b77d6db3142807b19b65913a526c"
PLAN_SHA = "17f5511523b5245e9aca57ec49f08b69f9f5b11612b2d0bdf35005c247f47a86"


def receipt(origin, run_id, fit, forecast):
    d.need(
        type(origin) is str and re.fullmatch("[0-9a-f]{40}", origin), "source commit"
    )
    d.need(type(run_id) is int and run_id >= 0, "collection run")
    d.need(d.digest((d.HERE / "plan.md").read_bytes()) == PLAN_SHA, "plan bytes")
    d.need(json.loads(forecast["issue.json"])["plan"] == PLAN, "plan revision")
    return d.pretty(
        {
            "schema": "historical-collection-1",
            "stage": "collect",
            "revision": origin,
            "run": run_id,
            "plan": PLAN,
            "plan_sha256": PLAN_SHA,
            "seal_sha256": d.digest(seal()),
            "fit_sha256": d.digest(fit),
            "choices_sha256": d.digest(forecast["choices.csv"]),
            "issue_sha256": d.digest(forecast["issue.json"]),
            "credit": d.CREDIT,
            "project_measurements": 0,
        }
    )


def bind(locked, expected=None):
    issued = (d.RECORDS / "collection.json").read_bytes()
    card = json.loads(issued)
    fit = (d.RECORDS / "fit.csv").read_bytes()
    d.need(
        issued == receipt(card["revision"], card["run"], fit, locked[0]),
        "collection differs from reissue",
    )
    if expected is not None:
        d.need(
            expected == d.digest(issued), "collection digest from original run required"
        )
    return fit


def run(stage, write=False, original=""):
    d.need(stage in ("seal", "collect", "issue", "assess", "score"), "unknown phase")
    d.need(not write or stage in ("seal", "issue", "score"), "invalid write stage")
    snapshot = seal()
    store({"seal.json": snapshot}, write and stage == "seal")
    if stage == "seal":
        return
    if stage in ("collect", "assess"):
        committed((*FILES, "external/shortlist/records/seal.json"))
        print(
            "Revision", git("rev-parse", "HEAD").decode().strip(), d.CREDIT, flush=True
        )
        if stage == "collect":
            blob = d.acquire()
            d.export(blob)
            forecast = issue(blob)[0]
            head = git("rev-parse", "HEAD").decode().strip()
            report = receipt(
                head, int(os.environ.get("GITHUB_RUN_ID", "0")), blob, forecast
            )
            with (d.EXPORT / "collection.json").open("xb") as f:
                f.write(report)
            print(
                "::notice title=Verified historical collection::SHORTLIST-1",
                d.digest(report),
                flush=True,
            )
            print("Collection receipt", report.decode(), flush=True)
            print(
                "Forecast commitment",
                d.digest(forecast["choices.csv"]),
                d.digest(forecast["issue.json"]),
                flush=True,
            )
        else:
            locked = checked()
            committed(
                [
                    "external/shortlist/records/" + f
                    for f in ("fit.csv", "collection.json", *locked[0])
                ]
            )
            # First compare the receipt against the independently supplied
            # collection digest. Then reproduce fit rows from pinned files.
            fitted = bind(locked, original)
            d.need(d.acquire() == fitted, "source re-extraction mismatch")
            print("Verified collection", original, flush=True)
            print(
                "Before assessment",
                d.digest(locked[0]["choices.csv"]),
                d.digest(locked[0]["issue.json"]),
                flush=True,
            )
            requested = [m for _, _, _, m, _ in locked[1]]
            blob = d.acquire(requested)
            d.export(blob, requested)
            result = grade(locked, blob)
            print(
                "Score commitment",
                d.digest(result["losses.csv"]),
                d.digest(result["scores.json"]),
                flush=True,
            )
        return
    if stage == "issue":
        out = issue((d.RECORDS / "fit.csv").read_bytes())[0]
        store(out, write)
        print(json.loads(out["issue.json"])["changes_from_ridge"])
    if stage == "score":
        locked = checked()
        bind(locked)
        result = grade(locked, (d.RECORDS / "test.csv").read_bytes())
        store(result, write)
        print(
            "Primary difference, ppb",
            json.loads(result["scores.json"])["primary_mean_ppb"],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("phase", choices=("seal", "collect", "issue", "assess", "score"))
    p.add_argument(
        "--create",
        action="store_true",
        help="create new local results, never overwrite",
    )
    p.add_argument(
        "--collection",
        default="",
        help="SHA-256 from the originating collection notice, required to assess",
    )
    args = p.parse_args()
    run(args.phase, args.create, args.collection)
