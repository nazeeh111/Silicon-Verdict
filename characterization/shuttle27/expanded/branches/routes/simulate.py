"""Run the unchanged reference and preload tests on the three forced panels."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ... import checker, independent, panel, simulation
from ...relocation import harness, scan
from .. import place, trial
from . import prepare

PIN = "afab42cc1280d7715704e434adf4851be25f119773a2c7c4c2ac5dca34ff279c"


def assemblies():
    raw = prepare.CONFIG.read_bytes()
    require(digest(raw) == PIN, "unregistered placements")
    data = json.loads(raw)
    require(
        data["certificate"] == prepare.CERT
        and data["plan"] == prepare.PLAN
        and data["registration"] == prepare.REV
        and data["prior"] == trial.INPUTS
        and set(data["cases"]) == prepare.CASES.keys(),
        "trial identity",
    )
    for key, codes in prepare.CASES.items():
        row = data["cases"][key]
        require(
            row["name"] == key
            and row["addresses"] == list(codes)
            and len(row["sites"]) == len(row["lost"]) == 14
            and not set(row["lost"]) & set(row["sites"]),
            "site overlap",
        )
    return data


def expected(codes, phase):
    """Only SLOT and BANK lines should carry changed addresses."""
    result = []
    for line in trial.expected_log(phase):
        parts = line.split()
        if parts[0] in ("SLOT", "BANK"):
            i = int(parts[1])
            require(int(parts[2]) == trial.CODES[i], "unrecognized baseline")
            parts[2] = str(codes[i])
            line = " ".join(parts)
        result.append(line)
    return result


def accept(codes, phase, fault, rc, raw):
    lines = raw.decode("ascii").splitlines()
    if fault == 1:
        require(
            len(lines) == 3
            and lines[0]
            == f"REJECT selector expected={codes[0]} observed={codes[0] + 1}",
            "fault on another selector",
        )
        harness.check_messages(phase, 1, rc, [harness.CONTROL[phase][0], *lines[1:]])
    elif fault:
        harness.check_messages(phase, fault, rc, lines)
    else:
        require(
            rc == 0 and lines[:-1] == expected(codes, phase) and "$finish" in lines[-1],
            "unexpected selector or incomplete simulation",
        )
    require(raw == ("\n".join(lines) + "\n").encode("ascii"), "trace encoding")


def simulate(folder, model, key, streams):
    case = assemblies()["cases"][key]
    require(
        (folder / "assembly.json").read_bytes() == formatted(case), "different assembly"
    )
    codes = prepare.CASES[key]

    def check_files():
        require(
            all(
                digest((folder / k).read_bytes()) == v for k, v in case["files"].items()
            ),
            "changed inputs",
        )

    check_files()
    version = simulation.build(folder, model)
    require(
        version == checker.VERSION and (folder / "build.log").stat().st_size == 0,
        "unexpected compiler or messages",
    )
    report = {
        **place.HOLD,
        "model": model,
        "case": key,
        "compiler": version,
        "flags": simulation.DEFINES[model],
        "assemblies": PIN,
        "assembly": digest(formatted(case)),
        "phases": {},
    }
    for phase, name in harness.RAW.items():
        destination = folder / name
        extra = ["+retained"] if phase == "relocated" else []
        logs = {}
        for fault in [*range(1, len(harness.CONTROL[phase]) + 1), 0]:
            require(not destination.exists(), "partial or stale observation")
            command = ["vvp", "-i", model + ".vvp", f"+fault={fault}", *extra]
            rc, raw = simulation.run_process(folder, f"{phase}-{fault}", command, 10800)
            print(key, phase, fault, rc, raw[:90].splitlines()[:1], flush=True)
            accept(codes, phase, fault, rc, raw)
            logs[str(fault)] = {"exit": rc, "sha256": digest(raw), "bytes": len(raw)}
        received = destination.read_bytes()
        require(received == streams[phase], "different " + phase + " bytes")
        if phase == "relocated":
            scan.validate(received)
        else:
            independent.validate(received)
        report["phases"][phase] = {
            "bytes": len(received),
            "sha256": digest(received),
            "logs": logs,
        }
        print(key, phase, len(received), digest(received), flush=True)
    check_files()
    with (folder / "run.json").open("xb") as fp:
        fp.write(formatted(report))
    print(
        "ForcedPanel",
        json.dumps(report, sort_keys=True, separators=(",", ":")),
        flush=True,
    )
    return report


def run(folder, model, fetch=False):
    pinned = assemblies()
    observed, streams = prepare.build(folder, fetch)
    require(observed == pinned, "regeneration changed")
    for key in prepare.CASES:
        simulate(folder / key, model, key, streams)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model", choices=panel.MODELS)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    run(args.folder, args.model, args.fetch)
