"""Simulate pin requests and re-read individual retained register faults."""

import argparse
import json
import subprocess
import tempfile
import zlib
from collections import Counter
from pathlib import Path

from bench.carrytile.targets.drive import terminals
from characterization.library import CMOS, FIVE
from manufacturing.records import digest, formatted, require

from .. import proof
from ..bypass.design import write
from ..bypass.simulate import CELLS
from . import mapping
from . import visibility as v
from .design import HERE, MODES, WIDTHS

N = (v.N + 66 * 3) * len(v.ARMS)
PHASES = ("rtl", "mapped")
RECORDS = mapping.RECORDS / "pins"


def compile_command(phase, count=N):
    require(
        phase in PHASES and type(count) is int and 0 < count <= N, "simulation size"
    )
    models = [] if phase == "rtl" else list(CELLS)
    flags = (
        ["-DSV_CARRY_LOGIC"]
        if phase == "rtl"
        else ["-DINJECT", "-DFUNCTIONAL", "-DSIM"]
    )
    return [
        "iverilog",
        "-g2012",
        "-s",
        "tb",
        f"-DCOUNT={count}",
        *flags,
        "-o",
        "sim.vvp",
        *models,
        "dut.v",
        "pins.sv",
    ]


def compile_inputs(mode, width, phase, count=N):
    cmd = compile_command(phase, count)
    files = {"pins.sv": (HERE / "pins.sv").read_bytes()}
    if phase == "rtl":
        files["dut.v"] = mapping.source(mode, width)
    else:
        net, _ = mapping.recover(mapping.RECORDS, mode, width)
        files["dut.v"] = net
        graph = proof.Network(net.decode())
        order = graph.structure()["state"]
        require(len(order) == 142, "incomplete registers")
        files["terminals.vh"] = terminals(order[:64])
        for model in CELLS:
            raw = (CMOS / "verilog" / model).read_bytes()
            require(digest(raw) == FIVE["files"]["verilog/" + model], "cell identity")
            files[model] = raw
    return files, cmd


def pattern(mode, width):
    text = bytearray()
    queries = []
    for group, corner, trial in v.cases(mode, width):
        for arm in v.ARMS:
            steps, expected = trial.transaction(arm)
            text.extend(f"{trial.indices[0]} {trial.indices[1]}\n".encode())
            text.extend("".join(f"{code:05x}\n" for code in steps).encode("ascii"))
            queries.append((group, corner, trial, arm, expected))
    require(len(queries) == N, "shot count")
    return bytes(text), queries


def simulate(mode, width, phase, commands, count=N):
    require(type(count) is int and 0 < count <= N, "simulation size")
    require(len(commands.splitlines()) == count * 129, "command inventory")
    files, cmd = compile_inputs(mode, width, phase, count)
    files["commands.txt"] = commands
    with tempfile.TemporaryDirectory(prefix="sv-pins-") as t:
        tmp = Path(t).resolve()
        write(tmp, files)
        subprocess.run(cmd, cwd=tmp, check=True, timeout=360)
        result = subprocess.run(
            ["vvp", "sim.vvp"],
            cwd=tmp,
            stdout=subprocess.PIPE,
            timeout=14400,
            check=True,
        )
        mark = f"PASS shots={count} clocks={count * 20} injections={2 * count if phase == 'mapped' else 0}"
        require(
            result.stdout.splitlines().count(mark.encode()) == 1, "simulator completion"
        )
        raw = (tmp / "pins.bin").read_bytes()
        require(
            all((tmp / n).read_bytes() == b for n, b in files.items()), "mutated source"
        )
    return raw, cmd, {k: digest(vv) for k, vv in files.items()}


def observe(raw, queries, phase):
    require(
        phase in PHASES and len(queries) == N, "unexpected phase or incomplete queries"
    )
    span = 108 if phase == "rtl" else 324
    require(len(raw) == N * span, "missing or excess pin bytes")
    baseline = bytearray()
    counts = Counter()
    for n, (group, corner, trial, arm, expected) in enumerate(queries):
        data = raw[n * span : (n + 1) * span]
        require(data[:108] == expected, f"bad bank {phase} {group} {n} {arm}")
        baseline.extend(data[:108])
        if phase == "rtl":
            continue
        visible = []
        for lane, bit in enumerate(trial.indices):
            start = 108 + 108 * lane
            altered, restored = data[start : start + 54], data[start + 54 : start + 108]
            post = expected[54:81]
            byte = 4 * lane + bit // 8
            mask = 1 << (bit % 8)
            fault = bytearray(post)
            fault[byte] = (post[byte] & ~mask) | (data[byte] & mask)
            require(
                altered == fault + fault[::-1] and restored == post + post[::-1],
                f"wrong retained or released state {n} {lane} {bit}",
            )
            visible.append(int(altered != restored))
        key = f"{group}/{corner}/{arm}"
        counts[key + "/tested"] += 1
        counts[key + "/detected"] += sum(visible)
        counts[key + "/both"] += int(all(visible))
        if not arm.endswith("_held"):
            require(tuple(visible) == trial.visible, "preload prediction")
    return bytes(baseline), dict(counts)


def readback(path, size):
    stream = zlib.decompressobj()
    raw = stream.decompress(path.read_bytes(), size + 1)
    require(
        stream.eof and not stream.unused_data and len(raw) == size,
        "compressed pin stream",
    )
    return raw


def tool(args):
    result = subprocess.run(
        args, capture_output=True, text=True, check=True, timeout=60
    )
    return (result.stdout + result.stderr).splitlines()[0]


def run(folder, mode, width, generate):
    name = mapping.name(mode, width)
    commands, queries = pattern(mode, width)
    result = {}
    previous = None
    for phase in PHASES:
        leaf = folder / name
        stamp = leaf / (phase + ".json")
        path = leaf / (phase + ".bin.z")
        hashes = {
            "commands.txt": digest(commands),
            "pins.sv": digest((HERE / "pins.sv").read_bytes()),
        }
        if phase == "rtl":
            hashes["dut.v"] = digest(mapping.source(mode, width))
        else:
            net, record = mapping.recover(mapping.RECORDS, mode, width)
            hashes["dut.v"] = record["net"]
            graph = proof.Network(net.decode())
            hashes["terminals.vh"] = digest(terminals(graph.structure()["state"][:64]))
            hashes.update({k: FIVE["files"]["verilog/" + k] for k in CELLS})
        expected_count = N * (1 if phase == "rtl" else 3) * 108
        fresh = generate and not path.exists() and not stamp.exists()
        if fresh:
            print("Running", name, phase, flush=True)
            raw, cmd, inputs = simulate(mode, width, phase, commands)
            require(inputs == hashes, "file binding")
            tools = {"iverilog": tool(["iverilog", "-V"]), "vvp": tool(["vvp", "-V"])}
        else:
            raw = readback(path, expected_count)
            old = json.loads(stamp.read_bytes())
            cmd, tools = compile_command(phase), old["tools"]
        require(
            set(tools) == {"iverilog", "vvp"}
            and tools["iverilog"].startswith("Icarus Verilog version ")
            and tools["vvp"].startswith("Icarus Verilog runtime version "),
            "simulator identity",
        )
        baseline, counts = observe(raw, queries, phase)
        if previous is not None:
            require(previous == baseline, "RTL and mapped baseline disagree")
        previous = baseline
        doc = {
            "schema": "sv-encoded-pins-1",
            "phase": phase,
            "mode": mode,
            "width": width,
            "decision": "HOLD",
            "approved": False,
            "physical": False,
            "registration": mapping.REGISTRATION,
            "evidence": "functional_verilog",
            "tools": tools,
            "compile": cmd,
            "inputs": hashes,
            "clocks": 20 * N,
            "shots": N,
            "bytes": len(raw),
            "raw": digest(raw),
            "baseline": digest(baseline),
            "injections": 2 * N if phase == "mapped" else 0,
            "observations": counts,
        }
        if fresh:
            write(leaf, {stamp.name: formatted(doc), path.name: zlib.compress(raw, 9)})
        require(
            stamp.read_bytes() == formatted(doc)
            and readback(path, expected_count) == raw,
            "captured responses or record changed",
        )
        print(name, phase, len(raw), digest(raw), flush=True)
        result[phase] = doc
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--out",
        type=Path,
        help="generate missing results in a new or verified directory",
    )
    cli.add_argument("--mode", choices=MODES)
    cli.add_argument("--width", type=int, choices=WIDTHS)
    args = cli.parse_args()
    for m in [args.mode] if args.mode else MODES:
        for n in [args.width] if args.width is not None else WIDTHS:
            run(args.out or RECORDS, m, n, args.out is not None)
