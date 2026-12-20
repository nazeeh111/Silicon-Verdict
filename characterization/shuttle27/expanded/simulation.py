"""Build the panel and compare all observations with the pretest challenge."""

import argparse
import base64
import json
import subprocess
import zlib
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import challenge, panel

ASSEMBLY = "921af62c809eeef620113ca31168033606eae8e7174608ad45e0b7b59d5ee3a4"
PROGRAM = "6e281fe760236bcb488bf67c344e65136a4589318455757b1f49f172e725cff3"
READS = "a45d5685197a9920da2a9f0941c9252393428910feeacf1676a4eb93723b5997"
FAULTS = (
    "REJECT selector expected=417 observed=418",
    "REJECT slot=0 trial=0 op=2 addr=26 expected=d4 observed=d2",
    "REJECT slot=0 trial=0 op=4 addr=25 expected=00 observed=01",
    "REJECT slot=0 trial=0 op=4 addr=0 expected=ca observed=cb",
)
DEFINES = {
    "ideal": ["SV_CARRY_LOGIC"],
    "cells": ["FUNCTIONAL"],
    "routed": ["FUNCTIONAL", "GL_TEST"],
}


def prepare(folder, fetch, native):
    manifest = panel.build(folder, fetch, native)
    require(digest(formatted(manifest)) == ASSEMBLY, "assembly changed")
    body, expected = challenge.generate()
    require(digest(body) == PROGRAM and digest(expected) == READS, "stimulus changed")
    (folder / "program.txt").write_bytes(body)
    (folder / "testbench.sv").write_bytes((panel.s.HERE / "testbench.sv").read_bytes())
    return expected


def run_process(folder, label, command, timeout):
    file = folder / (label + ".log")
    with file.open("xb") as out:
        job = subprocess.run(
            command,
            cwd=folder,
            stdout=out,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        )
    data = file.read_bytes()
    return job.returncode, data


def build(folder, kind):
    cmd = [
        "iverilog",
        "-g2012",
        "-DSIM",
        "-DRTL_TESTBENCH",
        *["-D" + key for key in DEFINES[kind]],
        "-I.",
        "-s",
        "shuttle_trial",
        "-o",
        kind + ".vvp",
        *panel.sources(kind),
        "testbench.sv",
    ]
    rc, log = run_process(folder, "build", cmd, 3600)
    require(rc == 0, "compiler failed " + log[-1350:].decode(errors="replace"))
    with (folder / (kind + ".vvp")).open("rb") as f:
        f.readline(1024)
        line = f.readline(256).decode().strip()
    require(line.startswith(':ivl_version "'), "missing simulator version")
    print(kind, line, flush=True)
    return line


def expected_log():
    lines = ["CENSUS 1024 480 544 8 WRAP", "CONTROLS 256 256"]
    size = 0
    for j, loc in enumerate(panel.ADDRESSES):
        n = 48 * (j + 1)
        size += 96 * (27 if j < 6 else 43)
        lines.append(f"SLOT {j} {loc} {n} {size} {3 * n} {14 * n}")
    return lines + ["PASS 384 30720 5376 1152 23808"]


def execute(folder, kind, expected):
    for fault in (1, 2, 3, 4, 0):
        args = ["vvp", "-i", kind + ".vvp", f"+fault={fault}"]
        rc, log = run_process(folder, "fault-" + str(fault), args, 28800)
        lines = log.decode("ascii").splitlines()
        if fault:
            marker = FAULTS[fault - 1]
            reason = "selector or power mismatch" if fault == 1 else "read error"
            require(
                rc == 1
                and len(lines) == 3
                and lines[0] == marker
                and lines[1].startswith("FATAL: testbench.sv:")
                and lines[1].endswith(reason)
                and "Scope: shuttle_trial." in lines[2]
                and not (folder / "observed.bin").exists(),
                f"control {fault} failed " + str(lines[-5:]),
            )
            print(kind, marker, flush=True)
        else:
            require(
                rc == 0 and lines[:-1] == expected_log() and "$finish" in lines[-1],
                "nominal run incomplete " + str(lines[-5:]),
            )
            data = (folder / "observed.bin").read_bytes()
            require(data == expected, "wrong read bytes")
            print(kind, lines[-2], digest(data), flush=True)


def receipt(folder, kind, version, native):
    names = ["assembly.json", "program.txt", "testbench.sv", "observed.bin"]
    names.extend(f"fault-{i}.log" for i in range(5))
    if native:
        names.extend(["native-tt_defs.vh", "native-tt_user_module.v"])
    raw = {f: digest((folder / f).read_bytes()) for f in names}
    for f, sha in json.loads((folder / "assembly.json").read_bytes())["files"].items():
        require(digest((folder / f).read_bytes()) == sha, "changed input " + f)
    return {
        "model": kind,
        "native_generators": native,
        "compiler": version,
        "digests": raw,
        "decision": "HOLD",
        "physical": False,
        "assigned": False,
        "submitted": False,
    }


def notices(folder):
    # Public run diagnostics only. Never emit a model, path or vendor source file.
    items = {
        k: (folder / k).read_text()
        for k in ["result.json"] + [f"fault-{i}.log" for i in range(5)]
    }
    items["observed.bin"] = base64.b64encode(
        (folder / "observed.bin").read_bytes()
    ).decode()
    data = base64.b64encode(zlib.compress(formatted(items), 9)).decode()
    n = (len(data) + 2499) // 2500
    require(1 <= n <= 8, "oversized results")
    for i in range(n):
        print(
            f"::notice title=Carrier560 {i + 1} of {n}::"
            + data[i * 2500 : (i + 1) * 2500],
            flush=True,
        )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("model", choices=panel.MODELS)
    cli.add_argument("output", type=Path)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--native", action="store_true")
    cli.add_argument("--notices", action="store_true")
    args = cli.parse_args()
    folder = args.output
    expected = prepare(folder, args.fetch, args.native)
    version = build(folder, args.model)
    execute(folder, args.model, expected)
    body = formatted(receipt(folder, args.model, version, args.native))
    (folder / "result.json").write_bytes(body)
    if args.notices:
        notices(folder)
    print("Simulated", args.model, digest(body), "HOLD", flush=True)


if __name__ == "__main__":
    main()
