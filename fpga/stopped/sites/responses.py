"""Authenticated reads from a fresh pin simulation, plus operational rejection tests.

Use the actual measurement-driver classifier on saved simulation responses.
Never connect to an instrument. Keep corrupted captures in the study record.
"""

import argparse
import base64
import json
import subprocess
import zlib
from collections import Counter
from pathlib import Path

from firmware import fourway as fw

from .. import driver
from . import traces, transport
from .check import HERE, MODES, formatted, need, sha

ROOT = HERE / "serial"
REVISION = "1b639d8e3ab00a8a6fbf8e320b9a2db9fc7a48db"
RUN = 50662078523
JOBS = {"four": 156326910268, "exchange4": 156326910486}
LOGIC = {
    "four": "30f21ba919500a342ece53f16c9fe14371e9356396fa25ae5f44894a2f447e1c",
    "exchange4": "7d3f07b5ec77eee22c3ed115a4be5337c95d6282bed27f1f6ae573c2880132fd",
}
PINS = {
    "four": "54451eb9fd12213bd53f1845e45e0f77821cd697cfaf68f8e4a6fd77f2f6c987",
    "exchange4": "7670b1fa923360896f325a8468cab8c1c0080b9dd6848924adf5f87d5a72e9f2",
}


def decode(data):
    need(isinstance(data, str) and len(data) <= 2700, "invalid serial chunk")
    reader = zlib.decompressobj()
    try:
        result = reader.decompress(base64.b64decode(data, validate=True), 50913)
    except zlib.error as exc:
        raise ValueError("invalid compressed data") from exc
    need(
        reader.eof
        and len(result) == 50912
        and not reader.unused_data
        and not reader.unconsumed_tail,
        "truncated or extra bytes",
    )
    return result


def extract(mode, jobs, notes):
    picked = [r for r in jobs["jobs"] if r["id"] == JOBS[mode]]
    need(len(picked) == 1, "unexpected run")
    job = picked[0]
    need(
        job["head_sha"] == REVISION
        and job["run_id"] == RUN
        and job["name"] == f"shared ({mode})"
        and job["status"] == "completed"
        and job["conclusion"] == "success",
        "unsuccessful or wrong run",
    )
    wanted = {"logic", "wire"}
    payload = None
    for n in notes:
        title = n["title"]
        if title not in ("Shared circuit result", "Serial logic bytes"):
            continue
        need(
            n["annotation_level"] == "notice" and len(n["message"]) <= 3300,
            "annotation level",
        )
        doc = json.loads(n["message"])
        need(doc["mode"] == mode, "wrong layout")
        if title == "Serial logic bytes":
            need(
                payload is None
                and type(doc["part"]) is int
                and doc["part"] == 0
                and set(doc) == {"mode", "part", "text"},
                "extra fragment",
            )
            payload = decode(doc["text"])
            continue
        kind = doc["kind"]
        need(kind in wanted, "extra receipt")
        wanted.remove(kind)
        pins = kind == "wire"
        expected = {
            "kind": kind,
            "mode": mode,
            "parts": int(pins),
            "before": transport.BEFORE,
            "bytes": 50912 if pins else 28180480,
            "sha256": PINS[mode] if pins else LOGIC[mode],
            "physical": False,
            "approved": False,
            "decision": "HOLD",
        }
        need(formatted(doc) == formatted(expected), "incorrect job summary")
    need(
        not wanted and payload is not None and sha(payload) == PINS[mode],
        "missing or different original serial record",
    )
    return payload


def fetch(path=None):
    def source(name, url):
        if path:
            return json.loads((path / name).read_bytes())
        return json.loads(
            subprocess.check_output(
                ["gh", "api", "repos/nazeeh111/Silicon-Verdict/" + url], timeout=120
            )
        )

    jobs = source(f"jobs-{RUN}.json", f"actions/runs/{RUN}/jobs")
    return {
        m: extract(m, jobs, source(f"notes-{j}.json", f"check-runs/{j}/annotations"))
        for m, j in JOBS.items()
    }


def grade(mode, i, row):
    word = bytes.fromhex(row["word"])
    packet = fw.packet(mode, i, row["a"], 0, 1, 15)
    try:
        result = driver.classify(mode, packet, word, 0)
    except ValueError as exc:
        need(
            row["control_reject"] and str(exc) == "control or disabled lane changed",
            "unexplained guard failure",
        )
        return "rejected"
    need(
        not row["control_reject"] and result["wrong_bytes"] == row["changes"],
        "classifier disagreement",
    )
    return "arithmetic_mismatch" if row["changes"] else "clean"


def analyze(mode, blob):
    need(len(blob) == 50912 and sha(blob) == PINS[mode], "changed evidence")
    rows = []
    status = Counter()
    for j in range(43):
        results = transport.inspect(mode, j, blob[1184 * j : 1184 * (j + 1)])
        need(all(r["matches"] for r in results), "held prediction failed")
        for i, r in enumerate(results):
            category = grade(mode, i, r)
            b = bytes.fromhex(r["word"])
            if 1 <= j <= 41:
                status[category] += 1
                status["unanimous_wrong"] += int(r["unanimous_wrong"])
                status["unanimous_rejected"] += int(
                    r["unanimous_wrong"] and category == "rejected"
                )
                status["unexpected_command"] += int(bool(b[15] & 8))
                status["wrong_count"] += int((b[15] & 7) != 1)
            rows.append({"case": j, "a": r["a"], "word": r["word"], "class": category})
    need(
        len(rows) == 172 and status["unanimous_wrong"] == status["unanimous_rejected"],
        "driver allowed unanimous error",
    )
    return {
        "mode": mode,
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "run": RUN,
        "revision": REVISION,
        "job": JOBS[mode],
        "freeze": transport.BEFORE,
        "fixture": {key: sha(v) for key, v in transport.inputs(mode).items()},
        "predictions_matched": len(rows),
        "shared_only": dict(status),
        "sha256": sha(blob),
        "readouts": rows,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group()
    source.add_argument("--fetch", action="store_true")
    source.add_argument("--from-files", type=Path)
    p.add_argument("--record", action="store_true")
    p.add_argument("--compare", type=Path, help="new transport test root")
    args = p.parse_args()
    online = fetch(args.from_files) if args.fetch or args.from_files else None
    if args.record:
        if not online:
            p.error("record requires the original job responses")
        records = {m: analyze(m, online[m]) for m in MODES}
        ROOT.mkdir(exist_ok=False)
        for mode in MODES:
            (ROOT / (mode + ".bin")).write_bytes(online[mode])
            (ROOT / (mode + ".json")).write_bytes(formatted(records[mode]))
    for mode in MODES:
        blob = (ROOT / (mode + ".bin")).read_bytes()
        if online:
            need(blob == online[mode], "different public response")
        result = analyze(mode, blob)
        need(
            formatted(result) == (ROOT / (mode + ".json")).read_bytes(),
            "classification changed",
        )
        if args.compare:
            need(traces.wire(mode, args.compare / mode) == blob, "different replay")
        print(mode, result["predictions_matched"], result["shared_only"])
    print("101,824 serial bytes verified, 344 simulated captures, HOLD")


if __name__ == "__main__":
    main()
