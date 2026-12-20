"""Validate raw simulated scan files and preserve the first complete local runs."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from characterization.shuttle27 import assemble as a
from characterization.shuttle27 import inputs, simulation
from characterization.shuttle27.space import slots
from manufacturing.records import digest, formatted, require

from . import carrier, formal, reader
from . import signatures as sig

LOGIC = "f4b189d161891d3f4086beea83514ef99e7fc519c388752bd70052d81e3e1f40"
ROOT = sig.HERE / "observations"
FILES = ["trial.json"] + [
    f"fault-{i}.{suffix}" for i in range(4) for suffix in ("log", "bin")
]


def proof():
    src, swap, mutant, joint = formal.sources()
    record = (sig.HERE / "logic.json").read_bytes()
    doc = json.loads(record)
    require(
        digest(record) == LOGIC
        and doc["primary"] == digest(src.encode())
        and doc["exchanged"] == digest(swap.encode())
        and doc["substitution"] == digest(mutant.encode())
        and doc["miter"] == digest(joint.encode())
        and doc["table"] == digest(formal.BENCH.encode())
        and doc["scripts"]
        == [digest(k.encode()) for k in (formal.TRUTH_SCRIPT, formal.EQUIV_SCRIPT)]
        and doc["approved"] is doc["physical"] is False
        and doc["plan"] == sig.PIN
        and doc["decision"] == "HOLD",
        "changed source check",
    )


def programs():
    stimulus, summary = reader.contract()
    base = a.REGISTRY.read_bytes()
    require(digest(base) == simulation.REG, "wrong original digital fixture")
    fixed = {
        k: v
        for k, v in json.loads(base)["fixture"].items()
        if k not in ("modules.yaml", "tt_user_module.v")
    }
    fixed.update(
        {
            "program.txt": digest(stimulus),
            "sites.svh": digest(carrier.watches()),
            "tb.sv": digest((sig.HERE / "identity.sv").read_bytes()),
            "probe.svh": digest(simulation.probe()),
        }
    )
    return summary, fixed


def scope(record, name, program, expected, native):
    rev, kind, replacement = carrier.RUNS[name]
    require(
        record["plan"] == sig.PIN
        and record["name"] == name
        and record["kind"] == kind
        and record["physical"] is record["approved"] is record["assigned"] is False
        and record["decision"] == "HOLD"
        and record["replacement"] is replacement
        and record["reverse"] is rev
        and type(record["upstream_generator"]) is bool
        and (not native or record["upstream_generator"])
        and record["carrier"] == inputs.PIN
        and record["map"] == digest((slots.m.HERE / "slots.csv").read_bytes())
        and formatted(record["program"]) == formatted(program)
        and set(record["readouts"]) == set("0123"),
        "case identity",
    )
    actual = record["design"]
    fixed = dict(expected)
    if replacement:
        text = formal.sources()[2].encode()
        fixed["source-four.v"] = digest(a.project(text, "four", "source"))
    if native:
        inputs.sources()
        grid = carrier.placement(rev)
        fixed["modules.yaml"] = digest(a.occupancy(grid))
        fixed["tt_user_module.v"] = digest(a.expand_slots(grid))
    require(
        set(actual) == set(fixed) | {"modules.yaml", "tt_user_module.v"}
        and all(actual[k] == v for k, v in fixed.items())
        and all(re.fullmatch("[0-9a-f]{64}", v) for v in actual.values()),
        "fixture binding",
    )


def inspect_fault(index, data, log, rev):
    # Keep no path or operator information in the archived logs.
    first = slots.candidates()[0][-1]
    lines = log.decode("ascii").splitlines()
    if index == 1:
        require(
            data == b""
            and len(lines) == 2
            and re.fullmatch(r"FATAL: tb\.sv:\d+: wrong address", lines[0])
            and re.fullmatch(r"\s+Time: \d+\s+Scope: shuttle_trial\.stable", lines[1]),
            "address rejection",
        )
        return
    require(
        lines
        and re.fullmatch(r"tb\.sv:\d+: \$finish called at \d+ \(1ps\)", lines[-1]),
        "completion record",
    )
    if index == 0:
        expected = ["SELECT 1024 320 704 14", "REFERENCE 256 256"]
        expected += [
            f"SITE {j} {s[-1]} 9 2304 181" for j, s in enumerate(slots.candidates())
        ]
        require(lines[:-1] == expected + ["DONE 0"], "wrong site or control summary")
        return
    n = {2: 1, 3: 3}[index]
    require(
        lines[:-1] == [f"SITE 0 {first} 9 2304 {9 * (18 + n)}", f"DONE {index}"],
        "wrong exposure count",
    )
    mode = reader.mode_at(first, rev)
    require(
        len(data) == 2304 and not reader.analyze(mode, data)["exact"],
        "pulse fault credited",
    )
    normal = reader.replies(mode)
    for p in range(0, 2304, 256):
        pos = p + (n * 2 - 1) * 32
        require(
            data[p : p + 224] == normal[p : p + 224]
            and data[p + 224 : p + 256] == normal[pos : pos + 32],
            "wrong fault response",
        )


def check(root, native=False):
    proof()
    program, fixed = programs()
    cases = {}
    content = {}
    fingerprint = {}
    for name, (rev, _, _) in carrier.RUNS.items():
        files = {f: (root / name / f).read_bytes() for f in FILES}
        r = json.loads(files["trial.json"])
        require(files["trial.json"] == formatted(r), "noncanonical receipt")
        scope(r, name, program, fixed, native)
        identity = (r["design"]["modules.yaml"], r["design"]["tt_user_module.v"])
        require(fingerprint.setdefault(rev, identity) == identity, "different carrier")
        for idx in range(4):
            data = files[f"fault-{idx}.bin"]
            require(digest(data) == r["readouts"][str(idx)], "different scan file")
            inspect_fault(idx, data, files[f"fault-{idx}.log"], rev)
        labels = reader.validate(rev, files["fault-0.bin"])
        require(len(labels) == 14, "missing position")
        # Platform-specific $finish metadata and the alternative generation
        # switch are deliberately outside this cross-platform comparison.
        cases[name] = {
            "raw": r["readouts"],
            "labels": labels,
            "design": r["design"],
            "simulation_only": True,
        }
        content[name] = files
    require(len(set(fingerprint.values())) == 2, "missing reverse")
    for lhs, rhs in (
        ("left-source", "left-routed"),
        ("right-source", "right-routed"),
        ("left-source", "substitute"),
    ):
        for i in range(4):
            key = f"fault-{i}.bin"
            require(content[lhs][key] == content[rhs][key], "byte comparison")
    require(
        content["left-source"]["fault-0.bin"] != content["right-source"]["fault-0.bin"],
        "unchanged site roles",
    )
    return content, {
        "plan": sig.PIN,
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "cases": cases,
        "sites_per_case": 14,
        "planned_site_runs": 56,
        "substitution_site_runs": 14,
        "reference_packets": 56,
        "challenge_packets": 56 * 8,
        "planned_read_bytes": 56 * 2304,
        "substitution_read_bytes": 14 * 2304,
        "program": program,
        "logic": LOGIC,
    }


def publish(source):
    content, report = check(source)
    ROOT.mkdir(exist_ok=False)
    for name, files in content.items():
        folder = ROOT / name
        folder.mkdir()
        for filename, body in files.items():
            with (folder / filename).open("xb") as out:
                out.write(body)
    with (ROOT / "summary.json").open("xb") as out:
        out.write(formatted(report))


PINNED = "77db92a4ffb00ae91c9b4b6b6e9a1ce94dc5818fb558a865efb85bf81ba036b9"
RUN = 50630287198
JOB = 156227311354
REVISION = "f2775af876b36ce6ad0a6ed10a5a28fc1492d0b5"


def provenance(jobs, notes, data):
    candidates = [j for j in jobs["jobs"] if j["id"] == JOB]
    require(len(candidates) == 1, "missing job")
    job = candidates[0]
    require(
        job["name"] == "identity"
        and job["head_sha"] == REVISION
        and job["run_id"] == RUN
        and job["status"] == "completed"
        and job["conclusion"] == "success",
        "job scope",
    )
    found = [n for n in notes if n["title"] == "Selector identity"]
    require(
        len(found) == 1
        and found[0]["annotation_level"] == "notice"
        and found[0]["message"] == digest(data) == PINNED,
        "Linux results differ",
    )


def fetch(part):
    return json.loads(
        subprocess.check_output(
            ["gh", "api", "repos/nazeeh111/Silicon-Verdict/" + part], timeout=160
        )
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    action = p.add_mutually_exclusive_group()
    action.add_argument("--record", type=Path, help="archive complete local files once")
    action.add_argument(
        "--native", type=Path, help="read an upstream-generated clean run"
    )
    p.add_argument(
        "--fetch",
        action="store_true",
        help="compare the public Linux job digest to all five regenerated trial receipts",
    )
    args = p.parse_args()
    if args.record:
        publish(args.record)
    _, report = check(args.native or ROOT, args.native is not None)
    data = formatted(report)
    require(digest(data) == PINNED, "unexpected input, readout or assignment")
    if args.fetch:
        provenance(
            fetch(f"actions/runs/{RUN}/jobs"),
            fetch(f"check-runs/{JOB}/annotations"),
            data,
        )
        print("Matched public job", JOB, "at", REVISION)
    if not args.native or (ROOT / "summary.json").is_file():
        require(
            (ROOT / "summary.json").read_bytes() == data, "different combined result"
        )
    print(
        "56 site cases and 14 substitution controls, logic models only.",
        digest(data),
        "HOLD",
    )
    if args.native:
        print("::notice title=Selector identity::" + digest(data))


if __name__ == "__main__":
    main()
