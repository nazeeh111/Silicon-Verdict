"""Check fixed clear-path examples on complete simulated serial returns.

Use only simulation-time XORs at primitive outputs. Every clocked boundary
other than these simulation selects is driven by serial commands or pins.
"""

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

from ....check import MODES, formatted, need, sha
from ... import simulate, wire, wire_report
from . import acquire, guards, model, record
from .synthesis import put

PANEL = "dd82c1a79442af780dfb3886726b9c63ae98b0f85235245f0286af9bd091a509"
FREEZE = "453ec2ee17daaedc911a2c7526a0a141a0556a6e"
ENGINES = ("iverilog", "verilator")


def forecasts():
    data = guards.OUTPUT.read_bytes()
    need(sha(data) == PANEL and guards.generate() == data, "different follow-up probes")
    return json.loads(data)


def instrument(mode):
    files = record.read((record.BASE / mode / "experiment.tar.gz").read_bytes())
    text = files["post.v"].decode("ascii")
    mapping = json.loads(files["arithmetic.json"])
    panel = acquire.fanout(text, mapping)
    index = json.loads((record.BASE / mode / "index.json").read_bytes())
    need(
        panel == index["sites"]
        and len(panel) <= 41
        and sha(files["post.v"]) == model.LOGIC[mode],
        "targets",
    )
    return inject(mode, text, panel)


def inject(mode, text, panel):
    """Insert simulation selectors only after the caller verifies the image."""
    select = {item["q"]: j for j, item in enumerate(panel, 1)}
    out = []
    for line in text.splitlines():
        if line.startswith("module sv_stopped "):
            out.extend(
                [
                    line[:-2] + ", fault_select, second_select);",
                    "input [5:0] fault_select, second_select;",
                ]
            )
            continue
        if line.startswith("assign "):
            left, expression = line.split(" = ", 1)
            key = left.split()[1]
            if key in select:
                j = select.pop(key)
                need(
                    expression.endswith(";") and "/* LUT" in expression,
                    "target declaration",
                )
                line = f"{left} = ({expression[:-1]}) ^ (fault_select == 6'd{j}) ^ (second_select == 6'd{j});"
        out.append(line)
    need(not select, "unconnected select")
    return {
        "case.sv": ("\n".join(out) + "\n").encode("ascii"),
        "pins_tb.sv": wire.sources(mode)["pins_tb.sv"],
        "sites.json": formatted(panel),
    }


def panels(mode):
    spec = forecasts()
    rows = []
    for number, recording in enumerate(spec["images"][mode]["panel"], 1):
        a, b = recording["pair"]
        items = []
        for j, (x, value) in enumerate(
            zip(spec["questions"], recording["predictions"], strict=True)
        ):
            items.append(
                {
                    "run": number,
                    "tag": j,
                    "a": x % 256,
                    "q": x // 256,
                    "first": str(a),
                    "second": str(b),
                    "left": a,
                    "right": b,
                    "arm": "healthy" if not a else "challenge",
                    "bytes": value,
                }
            )
        rows.append(items)
    return rows


def decode(backend, blob, rows):
    if backend == "verilator":
        return wire.read(blob, rows)
    need(backend == "iverilog", "unknown backend")
    text = blob.decode("ascii").splitlines()
    n = len(rows)
    need(
        len(text) == 8 * n + 4
        and text[0] == f"START {rows[0]['first']} {rows[0]['second']} {n}",
        "header",
    )
    need(
        text[-3:-1]
        == [
            "CAUGHT 17 reset edges",
            f"PASS {4 * n} bursts, {8 * n} frames, idle fault and reset",
        ]
        and re.fullmatch(
            r"pins_tb\.sv:\d+: \$finish called at [0-9]+ \(1ps\)", text[-1]
        ),
        "trailer",
    )
    data = bytearray()
    for line in text[1:-3]:
        need(re.fullmatch("FRAME [0-9a-f]{16} [0-9a-f]{58}", line), "undefined data")
        data.extend(bytes.fromhex(line[6:]))
    return bytes(data)


def run(mode, backend, root):
    cases = panels(mode)
    source = instrument(mode)
    run_panel(mode, backend, root, cases, source, model.LOGIC[mode], PANEL, FREEZE)


def run_panel(
    mode,
    backend,
    root,
    cases,
    source,
    logic,
    schedule,
    registered,
    *,
    stimulus=wire.vectors,
    analyze=None,
):
    need(backend in ENGINES, "unknown serial simulator")
    root.mkdir(exist_ok=False, parents=True)
    for k, v in source.items():
        put(root, k, v)
    for j, rows in enumerate(cases, 1):
        put(root, f"{j:02d}.txt", stimulus(mode, rows))
    if backend == "verilator":
        tools = wire.compile_model(source, root)
        prefix = ["./test"]
    else:
        command = [
            "iverilog",
            "-g2012",
            "-s",
            "tb_pins",
            "-o",
            "test",
            "case.sv",
            "pins_tb.sv",
        ]
        with (root / "build.log").open("xb") as f:
            subprocess.run(
                command,
                cwd=root,
                stdout=f,
                stderr=subprocess.STDOUT,
                check=True,
                timeout=1800,
            )
        tools = {k: simulate.digest(Path(shutil.which(k))) for k in ("iverilog", "vvp")}
        tools["compiled_test"] = simulate.digest(root / "test")
        tools["compiler_log"] = simulate.digest(root / "build.log")
        prefix = ["vvp", "-i", "test"]
    raw = bytearray()
    notes = []
    for j, rows in enumerate(cases, 1):
        path = root / f"{j:02d}.log"
        command = prefix + wire.command(j, rows)[1:]
        print(mode, backend, j, "of", len(cases), command, flush=True)
        with path.open("xb") as f:
            status = subprocess.run(
                command,
                cwd=root,
                stdout=f,
                stderr=subprocess.STDOUT,
                timeout=28800,
                check=True,
            )
        data = decode(backend, path.read_bytes(), rows)
        raw.extend(data)
        notes.append(
            {
                "command": command,
                "returncode": status.returncode,
                "log": simulate.digest(path),
                "wire": sha(data),
            }
        )
        need(
            simulate.digest(root / "test") == tools["compiled_test"],
            "simulator changed",
        )
    put(root, "wire.bin", bytes(raw))
    result = (analyze or grade)(mode, cases, raw)
    receipt = {
        "image": mode,
        "source": logic,
        "schedule": schedule,
        "registered": registered,
        "tools": tools,
        "backend": backend,
        "inputs": simulate.hashes(source),
        "cases": notes,
        "wire": sha(raw),
        "score": sha(formatted(result)),
        "physical": False,
        "decision": "HOLD",
    }
    put(root, "record.json", formatted(receipt))
    put(root, "score.json", formatted(result))
    print(mode, backend, len(raw), "bytes", sha(raw), "HOLD", flush=True)


def grade(mode, cases, raw):
    result = []
    start = 0
    for number, rows in enumerate(cases):
        before = (0, 0, 0)
        observations = []
        same = []
        for j, row in enumerate(rows):
            chunk = bytes(raw[start : start + 296])
            before, reading = wire_report.driver_step(mode, row, chunk, before)
            same.append(chunk == raw[296 * j : 296 * (j + 1)])
            observations.append(reading)
            start += 296
        result.append(
            {
                "pair": [rows[0]["left"], rows[0]["right"]],
                "observations": observations,
                "full_equality_by_probe": same,
                "matches_healthy_path": all(same[:4]),
                "strict_preflight_pass": all(
                    not obs["reject_preflight"] for obs in observations[:4]
                ),
                "supplement_arithmetic_changes": any(
                    any(6 <= x <= 13 for x in obs["changes"])
                    for obs in observations[4:]
                ),
                "ten_matches": sum(obs["ten_match"] for obs in observations),
            }
        )
        if not number:
            need(all(o["status"] == "clean" for o in observations), "failed reference")
    need(start == len(raw), "extra data")
    return {
        "mode": mode,
        "wire": sha(raw),
        "bytes": len(raw),
        "trials": result,
        "decision": "HOLD",
        "physical": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("backend", choices=ENGINES)
    parser.add_argument("output", type=Path)
    arg = parser.parse_args()
    run(arg.mode, arg.backend, arg.output)
