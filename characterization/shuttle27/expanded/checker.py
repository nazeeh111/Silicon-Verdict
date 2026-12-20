"""Verify the raw three-model experiment, its provenance and any fresh run."""

import argparse
import base64
import json
import re
import subprocess
import zlib
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import independent
from . import simulation as sim

HERE = independent.BASE
ROOT = HERE / "evidence"
REV = "7cab036ff0701165963489bdd0b5c1b16947a5cf"
RUN = 50680051133
REPO = "nazeeh111/Silicon-Verdict"
JOBS = {
    "ideal": (
        156383319286,
        "f38ffe46fc234dd0c04584f9599e242df1d959f55e9aec532c6e0d290ba37d83",
    ),
    "cells": (
        156383319646,
        "26979b269aec7774274160c7cd1bee5976e7fa2929793963853ba5aa4769042d",
    ),
    "routed": (
        156383319506,
        "77266f64f867a2439a7e727e70e617a4e13501d40dac07e4e04d3d798e8e0778",
    ),
}
LOGS = tuple(f"fault-{i}.log" for i in range(5))
FILES = ("observed.bin", "result.json", *LOGS)
NATIVE = {
    "native-tt_defs.vh": "76bb529e045d3ff2a7ebb02af7d016af12155e11dc9583f3e3d327e6823ed65b",
    "native-tt_user_module.v": "a9eea0bc0bfab930d8640a2a5771a45accdec8f6019208634678a47c3d4d63b6",
}
VERSION = ':ivl_version "14.0 (devel)" "(s20260301-670-g2b8d42dc0-dirty)";'


def read_api(route):
    return json.loads(
        subprocess.check_output(
            ["gh", "api", "repos/" + REPO + "/" + route], timeout=120
        )
    )


def check_job(jobs, model):
    number, _ = JOBS[model]
    (row,) = [j for j in jobs["jobs"] if j["id"] == number]
    require(
        row["name"] == f"expanded ({model})"
        and row["head_sha"] == REV
        and row["run_id"] == RUN
        and row["status"] == "completed"
        and row["conclusion"] == "success"
        and row["html_url"]
        == f"https://github.com/{REPO}/actions/runs/{RUN}/job/{number}",
        "different simulation job",
    )
    for title in (
        "Restore the expanded public shuttle configuration and verify the placer",
        "Generate the carrier with both official templates and run all four controls",
    ):
        (step,) = [s for s in row["steps"] if s["name"] == title]
        require(step["conclusion"] == "success", "missing step " + title)


def unpack(notices):
    pieces = {}
    geometry = []
    for row in notices:
        if row["annotation_level"] != "notice":
            continue
        title = row["title"] or ""
        if title == "Expanded digital positions":
            geometry.append(json.loads(row["message"]))
        if title.startswith("Carrier560"):
            match = re.fullmatch(r"Carrier560 ([123]) of 3", title)
            require(
                match and match[1] not in pieces and len(row["message"]) <= 2500,
                "invalid segment",
            )
            pieces[match[1]] = row["message"]
    require(
        geometry
        == [
            {
                "assigned": False,
                "checks": 11200,
                "configuration": sim.panel.s.CARRIER,
                "decision": "HOLD",
                "mirrors": [49100, 1083640],
                "physical": False,
            }
        ],
        "placement check",
    )
    require(set(pieces) == set("123"), "missing captures")
    blob = base64.b64decode("".join(pieces[k] for k in "123"), validate=True)
    obj = zlib.decompressobj()
    plain = obj.decompress(blob, 64000)
    require(
        obj.eof and not obj.unused_data and not obj.unconsumed_tail,
        "truncated or oversized output",
    )
    items = json.loads(plain)
    require(set(items) == set(FILES) and formatted(items) == plain, "unexpected output")
    return {
        k: base64.b64decode(v, validate=True)
        if k == "observed.bin"
        else v.encode("ascii")
        for k, v in items.items()
    }


def public(cache=None):
    def take(name, route):
        if cache:
            return json.loads((cache / (name + ".json")).read_bytes())
        return read_api(route)

    jobs = take("jobs", f"actions/runs/{RUN}/jobs")
    output = {}
    for model, (num, _) in JOBS.items():
        check_job(jobs, model)
        rows = take(str(num), f"check-runs/{num}/annotations")
        output[model] = unpack(rows)
    return output


def assembly(data):
    require(digest(data) == sim.ASSEMBLY, "modified assembly")
    manifest = json.loads(data)
    require(
        manifest["decision"] == "HOLD"
        and manifest["approved"] is False
        and manifest["physical"] is False
        and manifest["assigned"] is False,
        "unauthorized release",
    )
    independent.assemble(manifest["cases"])
    require(
        tuple((r["address"], r["side"]) for r in manifest["cases"])
        == sim.panel.placement(),
        "unmatched placement",
    )
    require(
        sim.panel.s.snapshot()["repositories"]["shuttle"]
        == ["TinyTapeout/tinytapeout-ihp-27a", sim.panel.s.CARRIER],
        "different upstream",
    )
    require(
        manifest["files"]["probe.svh"] == digest(sim.panel.probes())
        and manifest["files"]["modules.yaml"]
        == "5e6f18f4fa0dac866be185bef112ede491f466fc4944dcada2c8cb0cd8073bb8"
        and digest(sim.panel.native.assignment_rows(sim.panel.SELECTION))
        == "4413ca1dddc9523e6b8451722ef61b4120aa7576942afe58d071fef2f488229b"
        and sim.panel.s.snapshot()["files"]["shuttle/modules.test.yaml"]["sha256"]
        == "73c7ae8d7cb980f0fa2994bfe5683bd8ad92df771a57ceccd249c2a5185d7ada",
        "different instrumentation",
    )


def validate(kind, files, *, archived=True):
    require(set(files) == set(FILES), "missing model files")
    # Compare bytes before checking a digest. A fresh build can use the reference
    # local expansion or run the upstream generators as well.
    report = independent.validate(files["observed.bin"])
    require(digest(files["observed.bin"]) == sim.READS, "readback")
    log = files["fault-0.log"].decode().splitlines()
    require(
        log[:-1] == sim.expected_log()
        and log[-1] == "testbench.sv:218: $finish called at 83972000000 (1ps)",
        "incomplete transcript",
    )
    for i, msg in enumerate(sim.FAULTS, 1):
        bad = files[f"fault-{i}.log"].decode().splitlines()
        reason = "124: selector or power mismatch" if i == 1 else "168: read error"
        domain = "stable" if i == 1 else "row"
        require(
            len(bad) == 3
            and bad[:2] == [msg, "FATAL: testbench.sv:" + reason]
            and re.fullmatch(
                r" +Time: [0-9]+  Scope: shuttle_trial\." + domain, bad[-1]
            ),
            f"fault {i} did not fail for the intended reason",
        )
    r = json.loads(files["result.json"])
    native = r["native_generators"]
    require(
        type(native) is bool and (native or not archived), "missing upstream templates"
    )
    hashes = {k: digest(value) for k, value in files.items() if k != "result.json"}
    hashes.update(
        {
            "assembly.json": sim.ASSEMBLY,
            "program.txt": sim.PROGRAM,
            "testbench.sv": digest((HERE / "testbench.sv").read_bytes()),
        }
    )
    if native:
        hashes.update(NATIVE)
    require(
        formatted(
            {
                "model": kind,
                "native_generators": native,
                "compiler": VERSION,
                "digests": hashes,
                "decision": "HOLD",
                "physical": False,
                "assigned": False,
                "submitted": False,
            }
        )
        == files["result.json"],
        "receipt, identity or file mismatch",
    )
    if archived:
        require(digest(files["result.json"]) == JOBS[kind][1], "not the original job")
    return report


def snapshot(folder):
    return {k: (folder / k).read_bytes() for k in FILES}


def verify(raw, meta):
    assembly(meta)
    program, reference = sim.challenge.generate()
    require(
        digest(program) == sim.PROGRAM and digest(reference) == sim.READS,
        "different program",
    )
    require(set(raw) == set(JOBS), "incomplete study")
    results = {}
    for kind, (number, _) in JOBS.items():
        report = validate(kind, raw[kind])
        require(raw[kind]["observed.bin"] == reference, "different responses")
        results[kind] = {
            "job": number,
            "lanes": report,
            "bytes": len(reference),
            "files": {k: digest(v) for k, v in raw[kind].items()},
        }
    return formatted(
        {
            "schema": "tt560-panel/1",
            "revision": REV,
            "run": RUN,
            "assembly": digest(meta),
            "models": results,
            "physical": False,
            "assigned": False,
            "submitted": False,
            "approved": False,
            "decision": "HOLD",
        }
    )


def record(raw, meta, root=ROOT):
    index = verify(raw, meta)
    root.mkdir(exist_ok=False)
    for model, items in raw.items():
        (root / model).mkdir()
        for key, data in items.items():
            with (root / model / key).open("xb") as f:
                f.write(data)
    (root / "assembly.json").write_bytes(meta)
    (root / "index.json").write_bytes(index)


def inventory(folder, expected):
    require(
        not folder.is_symlink()
        and {p.name for p in folder.iterdir()} == set(expected)
        and not any(p.is_symlink() for p in folder.iterdir()),
        "evidence inventory",
    )


def offline(root=ROOT):
    inventory(root, ["assembly.json", "index.json", *JOBS])
    raw = {}
    for model in JOBS:
        inventory(root / model, FILES)
        raw[model] = snapshot(root / model)
    index = verify(raw, (root / "assembly.json").read_bytes())
    require(index == (root / "index.json").read_bytes(), "stale evidence index")
    return raw


def compare(kind, folder, archived):
    meta = (folder / "assembly.json").read_bytes()
    assembly(meta)
    files = snapshot(folder)
    validate(kind, files, archived=False)
    for fname, sha in {
        **json.loads(meta)["files"],
        **json.loads(files["result.json"])["digests"],
    }.items():
        require(digest((folder / fname).read_bytes()) == sha, "different file " + fname)
    for key in (*LOGS, "observed.bin"):
        require(files[key] == archived[kind][key], "different " + key)
    print(kind, "fresh run matches all five logs and 23,808 bytes")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--fetch", action="store_true", help="check the pinned GitHub jobs and notices"
    )
    cli.add_argument("--cache", type=Path, help="use a local copy of the API responses")
    cli.add_argument(
        "--record",
        type=Path,
        metavar="ASSEMBLY",
        help="create the archive from the job notices once",
    )
    cli.add_argument(
        "--compare", nargs=2, metavar=("MODEL", "FOLDER"), action="append", default=[]
    )
    args = cli.parse_args()
    require(not (args.cache and args.fetch), "choose one source")
    raw = public(args.cache) if args.fetch or args.cache else None
    if args.record:
        require(raw is not None, "record only from the jobs")
        record(raw, args.record.read_bytes())
    archived = offline()
    if raw is not None:
        require(raw == archived, "original notice bytes changed")
        print("All three public jobs and nine fragments checked")
    for key, folder in args.compare:
        require(key in JOBS, "model")
        compare(key, Path(folder), archived)
    print("3 models, 71,424 simulated bytes verified, zero devices. HOLD")


if __name__ == "__main__":
    main()
