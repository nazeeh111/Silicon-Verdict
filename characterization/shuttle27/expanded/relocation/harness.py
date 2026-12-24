"""Run the two frozen input streams and require seven specific rejections."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import panel, simulation
from . import capacity as cap
from . import carrier

CONTROL = {
    "reference": (
        "REJECT selector expected=420 observed=421",
        *simulation.FAULTS[1:],
    ),
    "relocated": (
        "REJECT selector expected=420 observed=421",
        "REJECT scan step=14 expected=0 actual=1",
        "REJECT reply step=95 address=25 expected=00 actual=01",
    ),
}
REASONS = {
    "reference": (
        "selector or power mismatch",
        "read error",
        "read error",
        "read error",
    ),
    "relocated": ("selector or power mismatch", "scan address", "stopped response"),
}
RAW = {"reference": "observed.bin", "relocated": "preload.bin"}


def nominal(phase):
    if phase == "reference":
        lines = simulation.expected_log()
        return [
            line.replace("SLOT 0 417 ", "SLOT 0 420 ").replace(
                "SLOT 1 481 ", "SLOT 1 484 "
            )
            for line in lines
        ]
    return [
        f"BANK {j} {a} {(j + 1) * 2376} {(j + 1) * 38016} {(j + 1) * 256608}"
        for j, a in enumerate(cap.ADDRESSES[:6])
    ] + ["PASS 14256 1767744 228096 1539648"]


def check_messages(phase, fault, code, lines):
    if fault:
        require(
            code == 1
            and len(lines) == 3
            and lines[0] == CONTROL[phase][fault - 1]
            and lines[1].startswith("FATAL: testbench.sv:")
            and lines[1].endswith(REASONS[phase][fault - 1])
            and "Scope: shuttle_trial." in lines[2],
            f"unexpected {phase} rejection {fault} {lines[-5:]}",
        )
    else:
        require(
            code == 0 and lines[:-1] == nominal(phase) and "$finish" in lines[-1],
            "missing nominal results " + repr(lines[-5:]),
        )


def simulate(folder, kind, phase, expected):
    tail = ["+retained"] if phase == "relocated" else []
    output = folder / RAW[phase]
    logs = {}
    for fault in [*range(1, len(CONTROL[phase]) + 1), 0]:
        command = ["vvp", "-i", kind + ".vvp", f"+fault={fault}", *tail]
        code, raw = simulation.run_process(
            folder, phase + "-" + str(fault), command, 10800
        )
        lines = raw.decode("ascii").splitlines()
        logs[str(fault)] = {"exit": code, "lines": lines, "sha256": digest(raw)}
        check_messages(phase, fault, code, lines)
        if fault:
            require(not output.exists(), "partial file after rejection")
            print(phase, lines[0], flush=True)
        else:
            require(
                output.read_bytes() == expected, "different response from reference"
            )
            print(phase, lines[-2], digest(expected), flush=True)
    return logs


def run(folder, kind, fetch=False, native=False):
    manifest, original, preloads = carrier.build(folder, fetch, native)
    require(
        digest(formatted(manifest))
        == "3e9d5ab930a9d6a26f33f7eda4432e6a3341e45e895a945ab277e6d3564e7e82",
        "frozen assembly differs",
    )
    version = simulation.build(folder, kind)
    record = {
        "schema": "sv-relocation-1",
        "registered": cap.REGISTERED,
        "physical": False,
        "assigned": False,
        "approved": False,
        "decision": "HOLD",
        "model": kind,
        "compiler": version,
        "assembly": digest(formatted(manifest)),
        "native": {
            key: digest((folder / ("native-" + key)).read_bytes())
            for key in ("tt_defs.vh", "tt_user_module.v")
        }
        if native
        else {},
        "phases": {},
    }
    for phase, expected in (("reference", original), ("relocated", preloads)):
        record["phases"][phase] = simulate(folder, kind, phase, expected)
    for name, sha in manifest["files"].items():
        require(digest((folder / name).read_bytes()) == sha, "changed input " + name)
    bodies = {n: (folder / n).read_bytes() for n in ("assembly.json", *RAW.values())}
    record["files"] = {name: digest(b) for name, b in bodies.items()}
    destination = folder / "public"
    destination.mkdir()
    bodies["observation.json"] = formatted(record)
    for name, b in bodies.items():
        with (destination / name).open("xb") as f:
            f.write(b)
    print(json.dumps(record["files"], sort_keys=True))
    return record


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind", choices=panel.MODELS)
    p.add_argument("folder", type=Path)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--native", action="store_true")
    args = p.parse_args()
    run(args.folder, args.kind, args.fetch, args.native)
