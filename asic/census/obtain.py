"""Execute the published timing queries or recheck every raw response offline."""

import json
import subprocess
from argparse import ArgumentParser
from collections import Counter
from itertools import batched
from pathlib import Path

from asic.accumulator.study import pack, unpack
from asic.deployment import conditional, delivery, panel, stage
from asic.recurrence import archives, replay
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import forecast, inputs, pilot

OUT = stage.OUT / "census"
ROOT = inputs.HERE / "records"
KEY = "feedback-census"
PREFIX = "audit/deployment/census/"
PIN = "b8a81bb11a01a19c4e28f73216fcbf469bbdfa0da4693c97226dd4aa04b3b9f5"
RESPONSE = "response.json"


def examine(data, side, c, results, jobs, owners):
    """Classify actual replies against every consumer of a script."""
    require(results.keys() == jobs.keys() == owners.keys(), "incomplete response set")
    observations = {}
    for script, body in sorted(results.items()):
        require(digest(jobs[script][1].encode()) == script, "wrong script")
        for k in owners[script]:
            path = data["paths"][side][k]
            require(replay.command(path, c) == jobs[script][1], "script mismatch")
            answer = conditional.inspect(path, body)
            require(k not in observations, "duplicate")
            observations[k] = {
                "input": script,
                "reply": digest(body.encode()),
                "status": answer["status"],
                "fs": answer.get("required_fs"),
            }
    require(
        observations.keys() == data["paths"][side].keys(), "different lane inventory"
    )
    return observations


def controls(replies):
    _, training = pilot.read()
    checked = set()
    flags = []
    for side, assignments in replies.items():
        for c, block in assignments.items():
            for row in block.values():
                key = side, row["input"]
                if key in training:
                    corner, _, period, _ = training[key]
                    checked.add(key)
                    if c != corner or row["status"] != "exact" or row["fs"] != period:
                        flags.append([side, c, row["input"]])
    require(training.keys() == checked, "missing pilot control")
    return {"settings": len(checked), "flags": sorted(flags)}


def manifest(source, index, received):
    counts = Counter()
    calls = set()
    for side in panel.SIDES:
        for c in CORNERS:
            group = received[side][c]
            require(
                index[side][c].keys() == group.keys() == source["paths"][side].keys(),
                "path coverage",
            )
            for k, row in group.items():
                require(row["input"] == index[side][c][k], "changed request")
                calls.add((side, row["input"]))
                counts[row["status"]] += 1
    return {
        "schema": "sv-assignment-census-1",
        "evidence": "conditional_static_timing",
        "physical": False,
        "approved": False,
        "registration": forecast.PIN,
        "paths": inputs.PIN,
        "plan": inputs.PLAN,
        "gds": source["gds"],
        "coverage": dict(counts),
        "scripts": len(calls),
        "controls": controls(received),
        "observations": received,
    }


def execute(sta=None, fetch=False, saved=None):
    data = inputs.read()
    locked = forecast.read()
    registry = locked["scripts"]
    doing = sta is not None
    require(doing == (saved is None), "select acquisition or replay")
    if doing:
        verify(fetch)
        OUT.mkdir(exist_ok=False, parents=True)
    collected = {}
    names = set()
    for side in panel.SIDES:
        if doing:
            net = delivery.record(side, fetch)
            require(net[0]["gds_sha256"] == data["gds"][side], "assignment")
        collected[side] = {}
        for c in CORNERS:
            jobs, owners = inputs.batches(data, side, c)
            require(
                registry[side][c]
                == {k: uid for uid, keys in owners.items() for k in keys},
                "changed script",
            )
            evidence = {}
            for i, chunk in enumerate(batched(sorted(jobs), 200)):
                label = f"{side}-{c}-{i:03d}"
                filename = label + ".json"
                require(filename not in names, "duplicate chunk")
                names.add(filename)
                if doing:
                    replies = replay.run(
                        sta,
                        stage.OUT / ("checks-" + label),
                        net,
                        {k: jobs[k] for k in chunk},
                        3,
                    )
                    blob = pack(replies)
                    require(unpack(blob) == replies, "transcript truncation")
                    with (OUT / filename).open("xb") as stream:
                        stream.write(formatted(blob))
                else:
                    replies = unpack(json.loads(saved[PREFIX + filename]))
                require(sorted(replies) == list(chunk), "unexpected batch")
                evidence.update(replies)
                print(label, len(evidence), len(jobs), flush=True)
            collected[side][c] = examine(data, side, c, evidence, jobs, owners)
    summary = manifest(data, registry, collected)
    require(summary["scripts"] == locked["summary"]["scripts"], "changed inventory")
    body = inputs.encoded(summary)
    if doing:
        with (OUT / RESPONSE).open("xb") as stream:
            stream.write(body)
    else:
        require(
            saved.keys() == {PREFIX + n for n in [*names, RESPONSE]}
            and saved[PREFIX + RESPONSE] == body,
            "different census",
        )
    print("Responses", summary["coverage"], "pilot", summary["controls"], flush=True)
    return summary


def verify_freeze(m):
    for f in (
        inputs.FILE,
        inputs.SPEC,
        forecast.CHOICES,
        forecast.FILE,
        inputs.HERE / "inputs.py",
        inputs.HERE / "fit.py",
        inputs.HERE / "forecast.py",
        inputs.HERE / "pilot.py",
    ):
        original = subprocess.check_output(
            ["git", "show", m["head_sha"] + ":" + f.relative_to(panel.ROOT).as_posix()]
        )
        require(f.read_bytes() == original, "changed precommit " + f.name)


def read(raw=False, fetch=False, admit=False):
    buf = (ROOT / (KEY + ".json")).read_bytes()
    require(digest(buf) == PIN or PIN is None and raw and admit, "unverified receipt")
    files, receipt = archives.read(KEY, [RESPONSE], root=ROOT, prefix=PREFIX)
    result = files[RESPONSE]
    if raw or fetch:
        verify_freeze(receipt["manifest"])
        evidence = archives.raw(receipt, KEY, fetch)
        require(result == execute(saved=evidence), "changed timing response")
    else:
        evidence = inputs.read()
        require(
            result
            == manifest(evidence, forecast.read()["scripts"], result["observations"]),
            "receipt reconstruction",
        )
    print("CENSUS", digest(buf), result["scripts"], result["controls"], flush=True)
    return result


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--sta", type=Path)
    for arg in ("raw", "fetch", "admit"):
        p.add_argument("--" + arg, action="store_true")
    args = p.parse_args()
    if args.sta:
        execute(args.sta.resolve(), args.fetch)
    else:
        read(args.raw or args.fetch, args.fetch, args.admit)
