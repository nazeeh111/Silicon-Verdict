"""Check exact solver transcripts and regenerate both miters without running SAT."""

import argparse
import gzip
import io
import json
import re
import subprocess
import zlib
from pathlib import Path

from . import archive, check, proof
from .check import HERE, MODES, formatted, need, sha

STORE = HERE / "solver"
DIGESTS = {
    (
        "four",
        "original",
    ): "092a612bcb23658f30f6588e0f4c106c8e3c45368dba945c142f9755cdc8001e",
    (
        "four",
        "inverted",
    ): "5577bd3440bbcc9d2f25b1697cbd303313e0cad09127aa131535a3f0638c528f",
    (
        "exchange4",
        "original",
    ): "20cc74b8a6e31da6dc4c9e0ac2186d47042d69663b1a18581f7fc5acc9b92d3d",
    (
        "exchange4",
        "inverted",
    ): "75697feab821071f764e159424f7eed006f1a4b0108e346a1ef0c01f9672014a",
}


def evidence(log, mutant):
    text = log.decode("ascii")
    expected = "model found: FAIL!" if mutant else "no model found: SUCCESS!"
    need(
        text.count("-- Running command ") == 1
        and proof.query(mutant) in text
        and text.count("No constraints for initial state found.") == 1
        and text.count("SAT proof finished - ") == 1
        and "SAT proof finished - " + expected in text
        and "ERROR:" not in text
        and "Warning:" not in text,
        "unexpected Yosys execution",
    )
    if mutant:
        hits = {}
        for frame, sig, bits in re.findall(
            r"^\s+([12]) +\\(\w+) +\S+ +\S+ +([01]+)$", text, re.MULTILINE
        ):
            need((frame, sig) not in hits, "repeated model line")
            hits[frame, sig] = int(bits, 2)
        correct = 0x0101010101010101
        required = {
            ("1", "operand"): 1,
            ("1", "command"): 31,
            ("1", "current"): 0,
            ("2", "active"): 1,
            ("2", "bad"): 1,
            ("2", "current"): correct - 1,
            ("2", "wanted"): correct,
        }
        need(all(hits.get(k) == v for k, v in required.items()), "wrong SAT witness")
    return "counterexample" if mutant else "proved"


def decode(raw):
    d = zlib.decompressobj(31)
    try:
        body = d.decompress(raw, 300001)
    except zlib.error as exc:
        raise ValueError("corrupt Yosys report") from exc
    need(
        d.eof and len(body) <= 300000 and not d.unconsumed_tail and not d.unused_data,
        "damaged log",
    )
    return body


def verify(mode, root=STORE, *, original=True, fresh=False):
    raw = archive.read(mode)
    path = root / mode
    expected = {
        "mode": mode,
        "configuration": check.PARTS[mode],
        "netlist": check.DECODED[mode],
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "proofs": {},
    }
    logs = {}
    for key in ("inverted", "original"):
        mutated = key == "inverted"
        source = proof.harness(mode, raw, mutated)
        if fresh:
            need(source == (path / key / "proof.sv").read_bytes(), "Yosys inputs")
            log = (path / key / "solve.log").read_bytes()
        else:
            log = decode((path / (key + ".txt.gz")).read_bytes())
        if original:
            need(sha(log) == DIGESTS[mode, key], "changed SAT transcript")
        expected["proofs"][key] = {
            "source": sha(source),
            "query": proof.query(mutated),
            "outcome": evidence(log, mutated),
        }
        logs[key] = log
    need(
        formatted(expected) == (path / "proof.json").read_bytes(),
        "wrong solver receipt",
    )
    return expected, logs


def record(source):
    checked = {mode: verify(mode, source, fresh=True) for mode in MODES}
    STORE.mkdir(exist_ok=False)
    for mode, (result, logs) in checked.items():
        base = STORE / mode
        base.mkdir()
        (base / "proof.json").write_bytes(formatted(result))
        for key, log in logs.items():
            out = io.BytesIO()
            with gzip.GzipFile(
                filename="", mode="wb", fileobj=out, mtime=0, compresslevel=9
            ) as f:
                f.write(log)
            (base / (key + ".txt.gz")).write_bytes(out.getvalue())


RUN = 50658015992
REVISION = "380e486e2fb9dc1997879f53af7c9848e99079a5"
JOBS = {"four": 156321183902, "exchange4": 156321183683}


def match(mode, expected, jobs, notes):
    candidates = [j for j in jobs["jobs"] if j["id"] == JOBS[mode]]
    need(len(candidates) == 1, "job identity")
    job = candidates[0]
    need(
        job["head_sha"] == REVISION
        and job["name"] == f"proof ({mode})"
        and job["run_id"] == RUN
        and job["status"] == "completed"
        and job["conclusion"] == "success",
        "unverified run",
    )
    receipts = [r for r in notes if r["title"] == "Conditional storage proof"]
    need(
        len(receipts) == 1
        and receipts[0]["annotation_level"] == "notice"
        and formatted(json.loads(receipts[0]["message"])) == formatted(expected),
        "different Linux result",
    )


def fetch(suffix):
    return json.loads(
        subprocess.check_output(
            ["gh", "api", "repos/nazeeh111/Silicon-Verdict/" + suffix], timeout=150
        )
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--record", type=Path)
    group.add_argument("--compare", type=Path)
    p.add_argument(
        "--fetch",
        action="store_true",
        help="match both pinned Linux verification receipts",
    )
    args = p.parse_args()
    jobs = fetch(f"actions/runs/{RUN}/jobs") if args.fetch else None
    if args.record:
        record(args.record)
    for mode in MODES:
        result, _ = verify(mode)
        if args.fetch:
            match(mode, result, jobs, fetch(f"check-runs/{JOBS[mode]}/annotations"))
            print(mode, "matched", JOBS[mode], REVISION)
        if args.compare:
            doc, _ = verify(mode, args.compare, fresh=True, original=False)
            need(doc == result, "SAT outcome changed")
        print(
            mode, sha(formatted(result)), "checked solver logs and witness only, HOLD"
        )


if __name__ == "__main__":
    main()
