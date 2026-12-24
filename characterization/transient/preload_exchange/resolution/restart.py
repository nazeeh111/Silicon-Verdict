"""Recover only the interrupted 0.5 ps requests from their original manifests.

No tolerance, stop time, voltage, load, input or device is changed. All completed
traces from the first attempt stay in the analysis, including the finest grid
where available. Read and verify the failed trees before running any new job.
"""

import argparse
import json
import re

from manufacturing.records import REPOSITORY, digest, formatted, require, tree

from ... import integrity, simulator
from .. import evidence, live, monitor
from . import decks, run

FIRST = "4ca435427e94795a9bf88e25192c82955bf4727d"
PIN = "8650acd681380f5c82cff7b3de27ebbca6609766f0392ea6452ed6284e39f6ca"
KINDS = (".json", "-timing.json", "-solver.json")


def original(group):
    buf = (decks.ROOT / "interruptions.json").read_bytes()
    require(digest(buf) == PIN, "changed interruption register")
    register = json.loads(buf)
    require(formatted(register) == buf and group in register, "no interrupted traces")
    detail = register[group]
    body = detail["receipt"]
    files = integrity.bind(body)
    m, pin = body["manifest"], body["pin"]
    require(
        m["head_sha"] == FIRST
        and m["path"] == ".github/workflows/reproduce.yml"
        and m["run_attempt"] == 1
        and m["conclusion"] == "failure"
        and m["html_url"] == REPOSITORY + "/actions/runs/" + pin["run"]
        and m["artifacts"][0]["name"]
        == "audit-transient-operand-resolve-" + group + "-" + FIRST
        and body["physical"] is body["approved"] is False,
        "original workflow",
    )
    stopped = set(detail["stopped"])
    cases = decks.cases(group)
    require(
        stopped and stopped <= {k for k, v in cases.items() if v[-1] == "half"},
        "invalid restart list",
    )
    name = "resolution-" + group + "-request.json"
    control = decks.request(group, run.expected(group))
    predicted = {name, "pilot.json"} | {
        tag + ext
        for tag in cases
        for ext in (("-failure.json",) if tag in stopped else KINDS)
    }
    require(
        set(files) == predicted and files[name] == digest(formatted(control)),
        "unexpected products or request",
    )
    return detail


def diagnostic(tag, blob, code):
    failure = json.loads(blob)
    require(
        formatted(failure) == blob
        and failure["name"] == tag
        and failure["deck"] == code
        and failure["failure"] == "ValueError"
        and all(failure[k] == v for k, v in evidence.FLAGS.items())
        and set(failure["files"]) == {"log"},
        "different interrupted circuit",
    )
    log = simulator.unpack(failure["files"]["log"])
    match = re.search(
        r"Reference value\s*:\s*(\d+\.\d+e-08)\n"
        r"Error: memory required \((\d+) Bytes\)\n"
        r" +is more than memory available \((\d+) Bytes\)!\n"
        r"Setting the output memory is not possible\.\n\n"
        r"ERROR: fatal error in ngspice, exit\(1\)\n\Z",
        log,
    )
    require(
        match is not None
        and int(match[2]) > int(match[3]) > 0
        and "SV_TRANSIENT_COMPLETE" not in log
        and "No. of Data Rows" not in log
        and "Error: memory required" in failure["message"],
        "unrecognized solver termination",
    )
    return {
        "last_reference_s": match[1],
        "required_bytes": int(match[2]),
        "available_bytes": int(match[3]),
        "log_sha256": digest(log.encode()),
    }


def recover(group, fetch=False):
    info = original(group)
    receipt = info["receipt"]
    files = tree(receipt["pin"]["commit"], fetch)
    require(
        files.pop("manifest.json") == formatted(receipt["manifest"]),
        "changed failed manifest",
    )
    files.pop("README.md")
    require(
        {k: digest(v) for k, v in files.items()} == receipt["manifest"]["files"],
        "changed first attempt",
    )
    src = {k.removeprefix(integrity.PREFIX): v for k, v in files.items()}
    evidence.calibrate(src["pilot.json"])
    codes = run.expected(group)
    for tag, note in info["stopped"].items():
        actual = diagnostic(tag, src.pop(tag + "-failure.json"), codes[tag])
        require(actual == note, "different interruption")
    return src


def request(group):
    details = original(group)
    hashes = run.expected(group)
    return {
        **evidence.FLAGS,
        "schema": "sv-resolution-restart-1",
        "initial": details["receipt"]["pin"],
        "stopped": details["stopped"],
        "serial": True,
        "decks": {tag: hashes[tag] for tag in details["stopped"]},
    }


def check(group, fetch=False):
    src = recover(group, fetch)
    jobs = decks.prepare(group, fetch)
    codes = run.expected(group)
    require(
        {k: digest(v[0].encode()) for k, v in jobs.items()} == codes,
        "changed circuit on restart",
    )
    pending = request(group)["decks"]
    for tag, case in decks.cases(group).items():
        if tag in pending:
            continue
        report = evidence.analyze(
            tag, src[tag + ".json"], jobs[tag], "ss", case, codes[tag]
        )
        monitor.verify_startup(report, src[tag + "-solver.json"])
        evidence.compact_trace(report, case, decks.CORNER)
        require(
            formatted(report["summary"]) == src[tag + "-timing.json"], "prior timing"
        )
        print("Retain", tag, report["summary"]["rows"], flush=True)
    print("Interrupted", *pending, flush=True)
    return {k: jobs[k] for k in pending}


def resume(group, fetch=False):
    integrity.versions(simulator.tools())
    evidence.calibrate((simulator.OUT / "pilot.json").read_bytes())
    jobs = check(group, fetch)
    live.store("resolution-" + group + "-restart", request(group))
    for tag, job in jobs.items():
        run.observe(tag, decks.cases(group)[tag], job)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=decks.LOADS)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument(
        "--run", action="store_true", help="execute interrupted requests only"
    )
    args = parser.parse_args()
    (resume if args.run else check)(args.group, args.fetch)
