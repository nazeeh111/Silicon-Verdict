"""Verify real simulator records without copying expected bytes into the archive."""

import argparse
import base64
import json
import re
import zlib
from functools import lru_cache
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import checker as old
from . import certify, operations, run

ROOT = certify.BASE / "records"
REV = "e36ba7f2e1cad4a481652f2de01d6da62d8057dc"
RUN = 50682943791
JOBS = {
    "cells": (
        156392444861,
        "5d7c5d8b24f5bcb981581179ee32699abf3be9e4121114a8447ec15dc42db4b8",
    ),
    "routed": (
        156392445043,
        "c5d3231d030b1949ba95defea35222ddef43b11278adf6b763b34070ef3ee22c",
    ),
    "ideal": (
        156392445058,
        "3de207830fe9dce71b319e264225d62a2be0128d3cc8ae645a0f529bd66e259f",
    ),
}


def unpack(entries, *, prefix="WriteCapture", members=run.OBSERVATIONS):
    chunks = {}
    n = None
    for e in entries:
        label = e.get("title") or ""
        if not label.startswith(prefix):
            continue
        m = re.fullmatch(re.escape(prefix) + r" ([1-9][0-9]?) of ([1-9][0-9]?)", label)
        require(
            m and int(m[2]) <= 16 and e["annotation_level"] == "notice",
            "invalid fragment",
        )
        n = n or int(m[2])
        k = int(m[1])
        require(
            int(m[2]) == n and k <= n and k not in chunks and len(e["message"]) <= 2950,
            "wrong series",
        )
        chunks[k] = e["message"]
    require(n and len(chunks) == n, "incomplete output")
    decoder = zlib.decompressobj()
    blob = base64.b64decode("".join(chunks[i + 1] for i in range(n)), validate=True)
    content = decoder.decompress(blob, 110000)
    require(
        decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,
        "damaged bundle",
    )
    items = {}
    for key in members:
        size = int.from_bytes(content[:4], "big")
        require(0 < size <= len(content) - 4, "invalid member length")
        items[key] = content[4 : 4 + size]
        content = content[4 + size :]
    require(not content, "unexpected member")
    return items


def public(cache=None):
    def get(label, route):
        return (
            json.loads((cache / (label + ".json")).read_bytes())
            if cache
            else old.read_api(route)
        )

    tasks = get("jobs", f"actions/runs/{RUN}/jobs")["jobs"]
    results = {}
    for model, (job, _) in JOBS.items():
        (entry,) = [v for v in tasks if v["id"] == job]
        require(
            entry["conclusion"] == "success"
            and entry["status"] == "completed"
            and entry["run_id"] == RUN
            and entry["head_sha"] == REV
            and entry["name"] == f"expanded ({model})"
            and entry["html_url"]
            == f"https://github.com/{old.REPO}/actions/runs/{RUN}/job/{job}",
            "job did not complete as registered",
        )
        for title in (
            "Reproduce the alias and inspect private bytes before capture",
            "Restore the expanded public shuttle configuration and verify the placer",
        ):
            (step,) = [s for s in entry["steps"] if s["name"] == title]
            require(step["conclusion"] == "success", "wrong step")
        results[model] = unpack(get(str(job), f"check-runs/{job}/annotations"))
    return results


@lru_cache(maxsize=1)
def expected():
    meta = (old.ROOT / "assembly.json").read_bytes()
    old.assembly(meta)
    lock = run.panel.s.snapshot()
    shots, _, estimate = operations.programs()
    require(
        estimate == (certify.BASE / "predictions.json").read_bytes()
        and digest(estimate) == run.PRED,
        "predictions changed",
    )
    public = {"external/" + k: v["sha256"] for k, v in lock["files"].items()}
    return {
        **json.loads(meta)["files"],
        **public,
        "assembly.json": digest(meta),
        "adapter.v": "ef5bb75759687c3b9853ff30cf482ba19ec9c8eccf4d00af5b047b4319d924d9",
        "observe.sv": digest(run.harness()),
        "shots.txt": digest(shots),
    }


def check_files(kind, observed, *, historical=True):
    require(kind in JOBS and set(observed) == set(run.OBSERVATIONS), "file set")
    r = json.loads(observed["receipt.json"])
    gate = r["identity"]
    require(
        set(gate)
        == {"compiled_bytes", "compiled_sha256", "compiler_version", "drivers"}
        and gate["compiler_version"] == old.VERSION
        and type(gate["compiled_bytes"]) is int
        and gate["compiled_bytes"] > 0
        and set(gate["drivers"]) == {"vvp", "iverilog"}
        and all(
            re.fullmatch("[0-9a-f]{64}", v)
            for v in [gate["compiled_sha256"], *gate["drivers"].values()]
        ),
        "executable receipt",
    )
    native = r["native"]
    require(
        native == old.NATIVE or (not historical and native == {}),
        "unmatched native compiler",
    )
    sources = {k: expected()[k] for k in run.inventory(kind)}
    require(
        r["kind"] == kind
        and r["source_sha256"] == sources
        and r["compile"] == run.script(kind)
        and r["execute"] == run.CALL,
        "model inputs",
    )
    hashes = {k: digest(observed[k]) for k in ("captures.bin", "run.log")}
    require(
        observed["receipt.json"]
        == formatted(
            {
                "kind": kind,
                "compile": run.script(kind),
                "identity": gate,
                "source_sha256": sources,
                "native": native,
                "execute": run.CALL,
                "compile_stdout_sha256": digest(b""),
                "freeze": run.FREEZE,
                "predictions": run.PRED,
                "simulated": True,
                "physical": False,
                "approved": False,
                "assigned": False,
                "outputs": hashes,
                "decision": "HOLD",
            }
        ),
        "changed receipt",
    )
    lines = observed["run.log"].decode("ascii").splitlines()
    require(
        lines[:-1]
        == [
            "CENSUS 1024 480 544 8 WRAP",
            "CONTROLS 256 256",
            "PASS 0 96 1344 8640",
            "PASS 1 384 5376 30720",
            "PASS 2 384 5376 25536",
            "PASS 3 96 1344 11712",
            "PASS 4 96 1344 8832",
            "COMPLETE 1056 14784 85440",
        ]
        and lines[-1] == "observe.sv:252: $finish called at 261218300000 (1ps)",
        "incomplete acquisition",
    )
    certify.inspect(observed["captures.bin"])
    if historical:
        require(
            digest(observed["receipt.json"]) == JOBS[kind][1], "not the original build"
        )
    return gate


def manifest(items):
    require(set(items) == set(JOBS), "incomplete set")
    builds = {}
    for key, files in items.items():
        identity = check_files(key, files)
        builds[key] = {
            "job": JOBS[key][0],
            "identity": identity,
            "data": {name: digest(raw) for name, raw in files.items()},
        }
    require(
        len({r["identity"]["compiled_sha256"] for r in builds.values()}) == 3
        and len({r["data"]["captures.bin"] for r in builds.values()}) == 1,
        "expected three images and one observation",
    )
    return formatted(
        {
            "builds": builds,
            "commit": REV,
            "run": RUN,
            "predictions": run.PRED,
            "observed_bytes": sum(len(x["captures.bin"]) for x in items.values()),
            "devices": 0,
            "decision": "HOLD",
            "approved": False,
            "physical": False,
        }
    )


def create(data, root=ROOT):
    index = manifest(data)
    root.mkdir(exist_ok=False)
    for key, files in data.items():
        (root / key).mkdir()
        for name, blob in files.items():
            (root / key / name).write_bytes(blob)
    (root / "index.json").write_bytes(index)


def snapshot(folder):
    return {k: (folder / k).read_bytes() for k in run.OBSERVATIONS}


def offline(root=ROOT):
    old.inventory(root, [*JOBS, "index.json"])
    for key in JOBS:
        old.inventory(root / key, run.OBSERVATIONS)
    data = {k: snapshot(root / k) for k in JOBS}
    require((root / "index.json").read_bytes() == manifest(data), "stale record index")
    return data


def local(kind, folder, archive):
    files = snapshot(folder)
    actual = check_files(kind, files, historical=False)
    require(actual == run.build_id(folder), "simulator image or drivers changed")
    source = run.source_hashes(kind, folder)
    require(
        source == json.loads(files["receipt.json"])["source_sha256"], "changed inputs"
    )
    require(not (folder / "compile.log").read_bytes(), "compile diagnostic")
    for key in ("run.log", "captures.bin"):
        require(files[key] == archive[kind][key], "different local replies")
    print(kind, actual["compiled_sha256"], "fresh log and 85,440 bytes match")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, help="directory of original API responses")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--record", action="store_true")
    cli.add_argument(
        "--compare", nargs=2, metavar=("MODEL", "WORKDIR"), action="append", default=[]
    )
    args = cli.parse_args()
    require(not (args.cache and args.fetch), "choose one source")
    data = public(args.cache) if args.fetch or args.cache else None
    if args.record:
        require(data is not None, "original public jobs required")
        create(data)
    archive = offline()
    if data is not None:
        require(data == archive, "job output changed")
        print("All public receipts and raw replies match")
    for kind, folder in args.compare:
        local(kind, Path(folder), archive)
    print("3 executable identities, 256,320 recorded simulation bytes. HOLD")


if __name__ == "__main__":
    main()
