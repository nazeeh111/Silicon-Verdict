"""Recover and check the six public Linux captures from their job annotations.

Only a fixed-size series of request/response bytes and its validated receipt
are retained. No downloaded program or tool output is executed.
"""

import argparse
import base64
import json
import subprocess
import zlib
from pathlib import Path

from manufacturing.records import formatted, require

from . import evidence, run

RUN = 50648911147
REVISION = "575d379615f512d203df139a55f8549b0650e7ac"
JOBS = {"four": 156285760569, "exchange4": 156285760304}


def extract(encoded):
    require(
        isinstance(encoded, str) and len(encoded) <= 16000, "compressed frame length"
    )
    zipped = base64.b64decode(encoded, validate=True)
    reader = zlib.decompressobj()
    try:
        data = reader.decompress(zipped, 10657)
    except zlib.error as exc:
        raise ValueError("corrupt response") from exc
    require(
        len(data) == 10656
        and reader.eof
        and not reader.unused_data
        and not reader.unconsumed_tail,
        "incomplete or extra serial data",
    )
    return data


def records(index, notes):
    expect = set(run.RUNS)
    found = {}
    for mode, num in JOBS.items():
        candidates = [r for r in index["jobs"] if r["id"] == num]
        require(len(candidates) == 1, "missing Linux job")
        job = candidates[0]
        require(
            job["run_id"] == RUN
            and job["head_sha"] == REVISION
            and job["name"] == f"uart ({mode})"
            and job["status"] == "completed"
            and job["conclusion"] == "success",
            "job scope",
        )
        fragments = {}
        receipts = {}
        for note in notes(num):
            if note["title"] not in (
                "Arithmetic pin challenge",
                "Arithmetic pin bytes",
            ):
                continue
            require(
                note["annotation_level"] == "notice" and len(note["message"]) <= 3500,
                "bad annotation",
            )
            r = json.loads(note["message"])
            name = r["case"]
            require(
                name in expect and name.startswith(mode + "-"), "wrong controller job"
            )
            if note["title"] == "Arithmetic pin challenge":
                require(name not in receipts, "duplicate receipt")
                receipts[name] = r
                continue
            require(
                set(r) == {"case", "uart", "part", "text"}
                and type(r["part"]) is int
                and r["part"] in (0, 1)
                and type(r["text"]) is str
                and r["text"],
                "part metadata",
            )
            k = (name, r["part"])
            require(k not in fragments, "duplicate fragment")
            fragments[k] = r
        require(len(fragments) == 6 and len(receipts) == 3, "incomplete evidence")
        for name, receipt in receipts.items():
            parts = [fragments[(name, i)] for i in (0, 1)]
            require(all(v["uart"] == receipt["uart"] for v in parts), "receipt binding")
            data = extract("".join(v["text"] for v in parts))
            evidence.compare(name, receipt, data)
            found[name] = (formatted(receipt), data)
    require(set(found) == expect, "missing simulation")
    return found


def fetch(suffix):
    cmd = ["gh", "api", "repos/nazeeh111/Silicon-Verdict/" + suffix]
    return json.loads(subprocess.check_output(cmd, timeout=150))


def obtain(path=None):
    if path is None:
        jobs = fetch(f"actions/runs/{RUN}/jobs")
        return records(jobs, lambda job: fetch(f"check-runs/{job}/annotations"))
    jobs = json.loads((path / "jobs.json").read_bytes())
    return records(
        jobs, lambda job: json.loads((path / f"note-{job}.json").read_bytes())
    )


def store(archive, target=evidence.STORE):
    require(not target.exists(), "archive already exists")
    # Validate in memory. The only directory created is the requested output.
    cases = {}
    for name in run.RUNS:
        raw, blob = archive[name]
        receipt = json.loads(raw)
        require(raw == formatted(receipt), "noncanonical receipt")
        cases[name] = evidence.compare(name, receipt, blob)
    files, summary = evidence.combine(archive, cases)
    evidence.persist(files, summary, target)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fetch", action="store_true")
    mode.add_argument("--from-files", type=Path)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    payload = obtain(args.from_files)
    if args.record:
        store(payload)
    require(
        evidence.inspect(evidence.STORE, False)[0] == payload,
        "receipt or serial trace differs",
    )
    evidence.verify()
    print("Every byte and receipt matched Linux", RUN, REVISION)


if __name__ == "__main__":
    main()
