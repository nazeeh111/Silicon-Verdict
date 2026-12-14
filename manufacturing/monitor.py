"""Verify the controlled edge-monitor intervention on two generated practice layouts."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from bench.lineage import endpoints, monitor, physical, screen
from characterization.library import verify
from . import contest
from .records import HERE, digest, formatted, require

ROOT = HERE.parent
STORE = monitor.BASE / "monitor"
WORK = ROOT / "build/monitor-study"
BUILD = ".github/workflows/monitor-layout.yml"
REVISION = "09e16b711b3afb64fd7bde759efb2d681749c889"
AUDIT = "66b784bcd28ce8756a4232dd2ad3d0550c91528a"
PIN = "fb9f079f19ed18b0d5107d2affd714506798fca05b5300d8beca7311175995de"
POLICY = "590939876dead94912216fa482f41a68e9a6a2085123d12f5838bd001aae97d0"
REGISTRY = {
    "calibration": (
        "49252989955",
        "a6a3d6ae08042e92be055a3572c2a9bfdd2f0378a15478cadf58ca9623974977",
    ),
    "later": (
        "49252994441",
        "cecffc11e4b5c896f5690c5b513ca64ddd75f418d2ac0330bcf1c604487679f6",
    ),
}


def source(name):
    project = monitor.PROFILES[name]
    original = project.verify_sources()
    raw = (STORE / (name + ".json")).read_bytes()
    v = json.loads(raw)
    require(
        REGISTRY[name][1] == digest(raw)
        and v["profile"] == name
        and v["parent_sha256"] == project.VEHICLE
        and v["roster_sha256"] == project.COMMITMENT
        and v["chosen"] == original["chosen"]
        and v["role"] == "practice"
        and v["physical"] is v["approved_for_submission"] is False,
        "unregistered design",
    )
    altered = {k for k, h in v["checks"].items() if h != original["checks"][k]}
    require(
        altered == {"src/project.v", "test/tb.sv", "test/xunit.py"},
        "uncontrolled change",
    )
    return v


def inspect(name, fetch=False):
    pin = json.loads((STORE / name / "run.json").read_bytes())
    run, vehicle = REGISTRY[name]
    require(pin["run"] == run and pin["revision"] == REVISION, "different follow-up")
    v = source(name)
    out, files, _ = contest.inspect_vehicle(pin, v, vehicle, BUILD, fetch, johnson=True)
    out.update(
        monitor="johnson", parent_sha256=v["parent_sha256"], diagnostic_only=True
    )
    return out, files


def study(new):
    original = physical.baseline()
    results = {
        "schema": "sv-monitor-result-1",
        "physical": False,
        "approved_for_submission": False,
        "policy": digest((monitor.BASE / "intervention.md").read_bytes()),
        "diagnostic_only": True,
        "primary_radius_ps": 25,
        "cases": {},
    }
    for key in REGISTRY:
        v = source(key)
        prior = original[key]
        record = new[key]
        require(
            record["transition"]["registers"] == 400
            and record["monitor"] == "johnson"
            and record["vehicle_sha256"] == REGISTRY[key][1]
            and record["commit"] == REVISION
            and record["parent_sha256"] == v["parent_sha256"] == prior["vehicle_sha256"]
            and record["diagnostic_only"] is True,
            "unregistered implementation",
        )
        trial = screen.outline(record)
        comparisons = screen.paired(prior, trial)
        (primary,) = [
            t for t in comparisons if t["endpoint"] == "held" and t["radius_ps"] == 25
        ]
        print(
            key,
            primary["complete_binary"],
            "to",
            primary["complete_johnson"],
            flush=True,
        )
        results["cases"][key] = dict(
            before=prior["gds_sha256"], after=trial, paired=comparisons
        )
    return results


def regenerate(sta, fetch):
    verify()
    reports = {}
    for key in REGISTRY:
        v = source(key)
        info, files = inspect(key, fetch)
        work = WORK / key
        work.mkdir(exist_ok=False, parents=True)

        def emit(dest):
            return monitor.create(key, dest / "chip")

        chip = emit(work)
        require(
            (chip / "diagnostic.json").read_bytes()
            == (STORE / (key + ".json")).read_bytes(),
            "non-reproducible roster",
        )
        subprocess.run(
            [sys.executable, "test/verify.py", "--full"],
            cwd=chip,
            check=True,
            timeout=1900,
        )
        record = (chip / "build/verify/verification.json").read_bytes()
        logic = json.loads(record)
        require(
            logic["rtl_sha256"] == v["checks"]["src/project.v"]
            and logic["rtl"] == "PASS trials=65556 checks=3607117"
            and logic["generic_gates"] == "PASS trials=276 checks=16717"
            and logic["negative"] == "edge-count mutation rejected",
            "unverified source",
        )
        (work / "verification.json").write_bytes(record)
        contest.analyze_vehicle(
            sta,
            info,
            files,
            monitor.PROFILES[key].PAIR,
            work,
            "monitor_" + key,
            emit,
            STORE / key / "implementation.json",
            johnson=True,
        )
        reports[key] = json.loads((work / "reports/implementation.json").read_bytes())
    output = formatted(study(reports))
    (WORK / "study.json").write_bytes(output)
    if (STORE / "study.json").is_file():
        require(output == (STORE / "study.json").read_bytes(), "different comparison")
    print("Paired intervention", digest(output))


def validated(raw=False, fetch=False):
    """Bind the study and both hardware proofs to the exact independent archive."""
    proof = (STORE / "manifest.json").read_bytes()
    require(digest(proof) == PIN, "report manifest changed")
    receipt = json.loads(proof)
    require(
        receipt["path"] == ".github/workflows/monitor-check.yml"
        and receipt["head_sha"] == "77b3dab2290837e0c59060555ea366f6bb1c3d9c"
        and receipt["html_url"]
        == "https://github.com/nazeeh111/Silicon-Verdict/actions/runs/49260728208"
        and receipt["conclusion"] == "success"
        and len(receipt["files"]) == 59
        and digest((monitor.BASE / "intervention.md").read_bytes()) == POLICY,
        "unregistered experiment",
    )
    paths = endpoints.load(AUDIT, PIN, fetch) if raw or fetch else None

    def saved(name, local):
        path = "audit/monitor-study/" + name
        payload = (STORE / local).read_bytes()
        require(
            digest(payload) == receipt["files"][path]
            and (paths is None or paths[path] == payload),
            "unverified " + name,
        )
        return json.loads(payload)

    reports = {}
    for name, (run, vehicle) in REGISTRY.items():
        logic = saved(name + "/verification.json", name + "/verification.json")
        record = saved(
            name + "/reports/implementation.json", name + "/implementation.json"
        )
        v = source(name)
        ref = json.loads((STORE / name / "run.json").read_bytes())
        require(
            logic["rtl_sha256"] == v["checks"]["src/project.v"]
            and logic["formal"]
            == "PASS 10 symbolic steps, 8 enabled clocks after reset, final read"
            and logic["rtl"] == "PASS trials=65556 checks=3607117"
            and logic["generic_gates"] == "PASS trials=276 checks=16717"
            and logic["negative"] == "edge-count mutation rejected"
            and record["transition"]["liberty"]
            == record["timing"]["tt"]["library_sha256"]
            and record["tasks"] == [item["task"] for item in v["chosen"]]
            and record["roster_sha256"] == v["roster_sha256"]
            and record["vehicle_sha256"] == vehicle
            and ref["run"] == run
            and ref["revision"] == REVISION,
            "different test, gate output or layout",
        )
        if paths is not None:
            info, files = inspect(name, fetch)
            require(
                all(record[k] == v for k, v in info.items()), "wrong implementation"
            )
            endpoints.recount(
                record, files, paths, "audit/experiments/monitor_" + name + "/"
            )
        reports[name] = record
    saved("study.json", "study.json")
    require(
        formatted(study(reports)) == (STORE / "study.json").read_bytes(),
        "paired screen changed",
    )
    return reports


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--raw",
        action="store_true",
        help="recount both original and intervention endpoint reports",
    )
    cli.add_argument("--sta", type=Path)
    cli.add_argument("--inspect", choices=REGISTRY)
    args = cli.parse_args()
    if args.sta:
        regenerate(args.sta, args.fetch)
    elif args.inspect:
        print(formatted(inspect(args.inspect, args.fetch)[0]).decode())
    else:
        if args.raw or args.fetch:
            physical.audit(raw=True, fetch=args.fetch)
        validated(args.raw, args.fetch)
        print(
            "Two verified practice designs. No use as measurements or for submission."
        )


if __name__ == "__main__":
    main()
