"""Public return records for the post-hoc serial preflight, with raw controls."""

import argparse
import json
import re
import tempfile
from pathlib import Path

from ....check import MODES, formatted, need, sha
from ... import simulate, wire, wire_delivery
from . import model, pins
from .synthesis import put

BASE = Path(__file__).resolve().parent / "pin-traces"


def logs(folder, mode, backend, number):
    raw = (folder / f"process-{number:02d}.txt").read_bytes()
    trailer = raw.splitlines()[-1]
    if backend == "verilator":
        wire_delivery.trailer(raw)
    else:
        need(
            re.fullmatch(rb"pins_tb.sv:\d+: \$finish called at \d+ \(1ps\)", trailer),
            "Icarus stop record",
        )
    need(
        not any(v in raw for v in (b"/Users/", b"/home/", b"/private/", b"/tmp/")),
        "personal path in simulation",
    )
    return raw


def verify(mode, backend, folder=None):
    need(mode in MODES and backend in pins.ENGINES, "request")
    if folder is None:
        folder = BASE / mode / backend
    tests = pins.panels(mode)
    files = pins.instrument(mode)
    result = read_panel(
        mode, backend, folder, tests, files, model.LOGIC[mode], pins.PANEL, pins.FREEZE
    )
    for row in result["trials"]:
        print(
            row["pair"],
            row["full_equality_by_probe"],
            row["strict_preflight_pass"],
            row["supplement_arithmetic_changes"],
            row["ten_matches"],
            flush=True,
        )
    return result


def read_panel(
    mode,
    backend,
    folder,
    tests,
    files,
    logic,
    schedule,
    registered,
    *,
    analyze=pins.grade,
):
    need(backend in pins.ENGINES, "unknown simulator")
    record = (folder / "record.json").read_bytes()
    tools = json.loads(record)["tools"]
    compilers = {"iverilog", "vvp"} if backend == "iverilog" else {"verilator"}
    need(
        set(tools) == compilers | {"compiler_log", "compiled_test"}
        and all(re.fullmatch("[0-9a-f]{64}", v) for v in tools.values()),
        "compiler identity",
    )
    cases = []
    wire_bytes = bytearray()
    for j, batch in enumerate(tests, 1):
        raw = logs(folder, mode, backend, j)
        seq = pins.decode(backend, raw, batch)
        command = wire.command(j, batch)
        if backend == "iverilog":
            command = ["vvp", "-i", "test", *command[1:]]
        cases.append(
            {"command": command, "wire": sha(seq), "returncode": 0, "log": sha(raw)}
        )
        wire_bytes.extend(seq)
    result = analyze(mode, tests, wire_bytes)
    expected = {
        "image": mode,
        "source": logic,
        "schedule": schedule,
        "registered": registered,
        "tools": tools,
        "backend": backend,
        "inputs": simulate.hashes(files),
        "cases": cases,
        "wire": sha(wire_bytes),
        "score": sha(formatted(result)),
        "physical": False,
        "decision": "HOLD",
    }
    need(
        record == formatted(expected)
        and (folder / "score.json").read_bytes() == formatted(result)
        and (folder / "wire.bin").read_bytes() == wire_bytes,
        "reconstructed process differs",
    )
    print(mode, backend, len(wire_bytes), "bytes", sha(wire_bytes))
    return result


def collect(mode, backend, src):
    files = pins.instrument(mode)
    need(
        all((src / k).read_bytes() == blob for k, blob in files.items()),
        "compiled sources",
    )
    tools = json.loads((src / "record.json").read_bytes())["tools"]
    need(
        simulate.digest(src / "build.log") == tools["compiler_log"]
        and simulate.digest(src / "test") == tools["compiled_test"],
        "build membership",
    )
    items = {
        n: (src / n).read_bytes() for n in ("record.json", "wire.bin", "score.json")
    }
    for j, batch in enumerate(pins.panels(mode), 1):
        need(
            wire.vectors(mode, batch) == (src / f"{j:02d}.txt").read_bytes(), "stimulus"
        )
        items[f"process-{j:02d}.txt"] = (src / f"{j:02d}.log").read_bytes()
    dest = BASE / mode / backend
    with tempfile.TemporaryDirectory() as temp:
        for name, raw in items.items():
            put(Path(temp), name, raw)
        verify(mode, backend, Path(temp))
        dest.mkdir(exist_ok=False, parents=True)
        for name in sorted(items, key=lambda k: k == "record.json"):
            put(dest, name, items[name])
            need((dest / name).read_bytes() == items[name], "readback")


def compare():
    spec = pins.forecasts()
    total = 0
    for mode in MODES:
        a, b = (verify(mode, backend) for backend in pins.ENGINES)
        need(formatted(a) == formatted(b), "simulators differ")
        need(
            (BASE / mode / "verilator/wire.bin").read_bytes()
            == (BASE / mode / "iverilog/wire.bin").read_bytes(),
            "raw data differ",
        )
        total += a["bytes"]
        check = spec["images"][mode]
        need(len(a["trials"]) == len(check["challengers"]) + 1, "omitted case")
    print("Both engines", total, "simulated bytes each. Decision HOLD.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--collect", type=Path)
    ap.add_argument("--backend", choices=pins.ENGINES)
    args = ap.parse_args()
    if args.collect:
        need(args.backend, "select one engine")
        for m in MODES:
            collect(m, args.backend, args.collect / m / args.backend)
    if args.backend:
        for m in MODES:
            verify(m, args.backend)
    else:
        compare()
