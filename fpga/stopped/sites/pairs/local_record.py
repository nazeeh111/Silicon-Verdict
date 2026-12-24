"""Recheck the continued local simulations against both archived Linux runs.

Only completed process receipts count. The bytes before each interrupted
process boundary are compared to the corresponding fresh process separately.
No simulator executable or original compiler log is part of the archive.
"""

import argparse
import json
from pathlib import Path

from ..check import MODES, formatted, need, sha
from . import continue_wire as resume
from . import wire, wire_record

HERE = Path(__file__).resolve().parent / "repetitions" / "continued"


def identity(mode, doc):
    files, groups = wire.prepare(mode)
    need(doc == wire.identity(mode, files, groups, doc["tools"]), "build identity")
    return sha(formatted(doc))


def match_prefix(mode, fragment, completed):
    batch = fragment["batch"]
    checked = completed[f"{batch:02d}.log"]
    count = fragment["partial_bytes"]
    prefix = checked[:count]
    need(
        0 < count < len(checked)
        and prefix.startswith(b"START ")
        and b"CAUGHT" not in prefix
        and prefix.endswith(b"\n")
        and sha(prefix) == fragment["partial_log"],
        "interrupted prefix does not match",
    )
    return prefix.count(b"FRAME ")


def verify(mode, data, report):
    record = wire_record.reopen(
        mode, (wire_record.STORE / (mode + ".z")).read_bytes(), full=False
    )
    wire_record.repetition(
        mode, (wire_record.REPEATED / (mode + ".z")).read_bytes(), record
    )
    current = wire_record.compare(mode, data, record)
    reproductions = wire_record.bundle(mode, data, current)
    pins, details, score = current
    old = report["prior"]
    fresh = report["continued"]
    need(
        identity(mode, old) == report["history"][0]["prior_build"]
        and fresh["tools"] == details["tools"],
        "wrong builds",
    )
    resume.match(old["tools"], fresh["tools"])
    stop = resume.verify_chain(
        mode, report["history"], identity(mode, fresh), details["results"]
    )
    need(
        len(report["history"]) == 1 and stop == {"four": 14, "exchange4": 10}[mode],
        "continuation size",
    )
    fragment = report["history"][0]["restart"]
    matched = match_prefix(mode, fragment, reproductions)
    need(
        len(report["other_attempt"]) == 3
        and report["other_attempt"]["batch"] == {"four": 5, "exchange4": 1}[mode],
        "separate attempt",
    )
    other = match_prefix(mode, report["other_attempt"], reproductions)
    need(
        report["decision"] == "HOLD"
        and report["physical"] is False
        and report["approved"] is False
        and report["archive"] == sha(data)
        and report["image"] == mode
        and report["bytes"] == len(pins)
        and report["wire"] == sha(pins)
        and sha(formatted(score)) == wire_record.SCORES[mode],
        "record mismatch",
    )
    return {
        "completed": len(details["results"]),
        "retained": stop,
        "retained_bytes": sum(d["bytes"] for d in details["results"][:stop]),
        "omitted_fragment_frames": [matched, other],
        "wire_bytes": len(pins),
        "frames": len(pins) // 37,
        "wire": sha(pins),
    }


def gather(mode, first, other, last):
    prior, spare, done = (p / mode for p in (first, other, last))
    files, batches = wire.prepare(mode)
    original, initial, cut = resume.audit(mode, prior, files, batches)
    _, short, second = resume.audit(mode, spare, files, batches)
    before = resume.history(mode, done)
    need(
        before == len(initial) and len(short) == second["batch"] - 1,
        "prior process count",
    )
    report = wire.verify(mode, done)
    need(initial == report["results"][:before], "prior receipt")
    for j, record in enumerate(short):
        need(record["wire"] == report["results"][j]["wire"], "other attempt mismatch")
    history = json.loads((done / "continuation.json").read_bytes())
    need(history[0]["restart"] == cut, "prior boundary")
    payload = (done / "wire.z").read_bytes()
    manifest = {
        "image": mode,
        "archive": sha(payload),
        "prior": original,
        "continued": json.loads((done / "build.json").read_bytes()),
        "history": history,
        "other_attempt": second,
        "bytes": report["bytes"],
        "wire": report["wire"],
        "physical": False,
        "decision": "HOLD",
        "approved": False,
    }
    print(mode, verify(mode, payload, manifest))
    HERE.mkdir(exist_ok=True, parents=True)
    for key, blob in ((".z", payload), (".json", formatted(manifest))):
        with (HERE / (mode + key)).open("xb") as f:
            f.write(blob)


def replay(mode):
    manifest = (HERE / (mode + ".json")).read_bytes()
    need(formatted(json.loads(manifest)) == manifest, "manifest encoding")
    return verify(mode, (HERE / (mode + ".z")).read_bytes(), json.loads(manifest))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--collect", nargs=3, type=Path, metavar=("ORIGINAL", "OTHER", "CONTINUED")
    )
    ap.add_argument("--mode", choices=MODES)
    args = ap.parse_args()
    for m in (args.mode,) if args.mode else MODES:
        if args.collect:
            gather(m, *args.collect)
        print(m, replay(m))
