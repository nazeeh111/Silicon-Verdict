"""Bind the fixed set of public builds to their unmodified zip and diagnostic outputs."""

import argparse
import json
import re

from manufacturing import contest, monitor
from manufacturing.records import REPOSITORY, TOP, digest, formatted, require, tree

from . import stage

BUILD = ".github/workflows/outline.yml"
REV = "814671d17b549cc7efb3db05631e4626203f51b8"
RUNS = {
    "2x1": "49291029595",
    "3x1": "49291035080",
    "2x2": "49291039758",
    "4x1": "49291044606",
}
BASE = stage.ROOT / "records"
ROOT = stage.monitor.ROOT
WORK = ROOT / "build/outline-study"


def manifest(sha, run, kit=False):
    require(re.fullmatch("[a-f0-9]{40}", sha), "use an exact git revision")
    payload = tree(sha)
    raw = payload.pop("manifest.json")
    payload.pop("README.md")
    meta = json.loads(raw)
    require(
        meta["head_sha"] == REV
        and meta["conclusion"] == "success"
        and meta["path"] == BUILD
        and meta["run_attempt"] == 1
        and meta["html_url"] == REPOSITORY + "/actions/runs/" + run
        and {name: digest(v) for name, v in payload.items()} == meta["files"]
        and sum(x["selected"] for x in meta["artifacts"]) == len(payload),
        "mismatched delivery",
    )
    if kit:
        require(
            set(payload) == {"tt_submission.zip"} and len(meta["artifacts"]) == 1,
            "package scope",
        )
    else:
        require(
            len(payload) == 96 and "submission/" + TOP + ".gds" in payload,
            "missing reports",
        )
    return meta


def pin(shape, git, kit):
    run = RUNS[shape]
    m = manifest(git, run)
    k = manifest(kit, run, True)
    (original,) = [q for q in m["artifacts"] if q["name"] == "tt_submission"]
    require(original["digest"] == k["artifacts"][0]["digest"], "mixed release")
    return {
        "evidence": git,
        "kit_tree": kit,
        "manifest_sha256": digest(formatted(m)),
        "revision": REV,
        "run": run,
    }


def extent(files, shape):
    raw = files["final/def/" + TOP + ".def"].decode()
    (scale,) = re.findall(r"(?m)^UNITS DISTANCE MICRONS (\d+) ;", raw)
    (xy,) = re.findall(r"(?m)^DIEAREA \( 0 0 \) \( (\d+) (\d+) \) ;", raw)
    w, h = stage.SIZES[shape]
    require(
        tuple(int(x) * 1000 for x in xy) == (int(scale) * w, int(scale) * h),
        "incorrect DEF outline",
    )
    metrics = json.loads(files["final/metrics.json"])
    require(abs(metrics["design__die__area"] - w * h / 1e6) < 1, "area units")


def inspect(shape, fetch=False, record=None):
    require(shape in stage.SIZES, "unknown area")
    if shape == "1x2":
        require(record is None, "reference immutable")
        v, files = monitor.inspect("later", fetch)
        extent(files, shape)
        return v, files
    if record is None:
        record = json.loads((BASE / shape / "run.json").read_bytes())
    require(
        record["revision"] == REV
        and record["run"] == RUNS[shape]
        and all(
            re.fullmatch("[0-9a-f]{40}", record[k]) for k in ("kit_tree", "evidence")
        ),
        "unregistered flow",
    )
    original, info = stage.templates()
    inputs = stage.locked()["designs"][shape]
    material = dict(original, checks=inputs["checks"])
    require(
        digest(stage.metadata(info, shape)) == material["checks"]["info.yaml"],
        "unmatched outline",
    )
    v, files, _ = contest.inspect_vehicle(
        record,
        material,
        digest(formatted(material)),
        BUILD,
        fetch,
        johnson=True,
        tiles=shape,
    )
    require(
        pin(shape, record["evidence"], record["kit_tree"]) == record,
        "different git references",
    )
    extent(files, shape)
    v.update(
        monitor="johnson", parent_sha256=original["parent_sha256"], diagnostic_only=True
    )
    return v, files


def store(shape, git, kit):
    data = pin(shape, git, kit)
    summary, _ = inspect(shape, record=data)
    folder = BASE / shape
    folder.mkdir(parents=True, exist_ok=True)
    for key, row in (("run", data), ("layout", summary)):
        p = folder / (key + ".json")
        expected = formatted(row)
        if not p.exists():
            with p.open("xb") as f:
                f.write(expected)
        require(p.read_bytes() == expected, "stored evidence changed")
        print(shape, key, digest(expected))
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--retain", nargs=3, metavar=("SHAPE", "REPORT", "ZIP"))
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--check", nargs="*", choices=stage.SIZES)
    args = p.parse_args()
    if args.retain:
        store(*args.retain)
    else:
        for name in args.check or stage.SIZES:
            evidence = inspect(name, args.fetch)[0]
            if name in RUNS:
                require(
                    formatted(evidence) == (BASE / name / "layout.json").read_bytes(),
                    "different data",
                )
            print(
                name,
                evidence["gds_sha256"],
                evidence["setup_slack_ns"],
                evidence["hold_slack_ns"],
                "HOLD",
            )
