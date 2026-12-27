"""Issue every registered quartet to RTL and independently mapped gates."""

import argparse
import json
import os
import subprocess
import tempfile
import zlib
from pathlib import Path

from characterization.library import CMOS, FIVE
from manufacturing.records import digest, formatted, require

from . import corpus, design, mapping

CELLS = ("sg13cmos5l_udp.v", "sg13cmos5l_stdcell.v")
PHASES = ("rtl", "mapped")


def source(layout, phase, maps):
    bench = (design.HERE / "steps.sv").read_bytes()
    data = {"steps.sv": bench}
    if phase == "rtl":
        data["dut.v"] = design.rtl(layout, "matched").encode()
        flags = ["-DSV_CARRY_LOGIC"]
    else:
        net, _ = mapping.reopen(maps / layout, layout, "matched", mapping.area_map())
        data["dut.v"] = net
        flags = ["-DFUNCTIONAL", "-DSIM"]
        for cell in CELLS:
            key = "verilog/" + cell
            raw = (CMOS / key).read_bytes()
            require(digest(raw) == FIVE["files"][key], "cell model")
            data[cell] = raw
    return data, flags


def run_tool(cmd, cwd):
    result = subprocess.run(
        cmd,
        cwd=cwd,
        env={**os.environ, "TMPDIR": ".", "LC_ALL": "C"},
        capture_output=True,
        timeout=14400,
        check=False,
    )
    require(
        result.returncode == 0,
        f"{cmd[0]} failed: {(result.stdout + result.stderr)[-720:]!r}",
    )
    return result.stdout


def input_files(layout, phase, maps, cases):
    data, flags = source(layout, phase, maps)
    data["program.txt"] = b"".join(cmd.encode() for _, group in cases for cmd in group)
    files = [] if phase == "rtl" else list(CELLS)
    compile_cmd = [
        "iverilog",
        "-g2012",
        "-s",
        "tb",
        "-DCOUNT=" + str(4 * len(cases)),
        *flags,
        "-o",
        "sim.vvp",
        *files,
        "dut.v",
        "steps.sv",
    ]
    return data, compile_cmd


def stage(folder, layout, phase, maps, cases, verify):
    require(folder.resolve() == folder.absolute(), "linked simulation folder")
    path = folder / (phase + ".json")
    blob = folder / (phase + ".z")
    data, cmd = input_files(layout, phase, maps, cases)
    cases_hash = digest(formatted([list(t) for t, _ in cases]))
    if path.is_file() or verify:
        receipt = json.loads(path.read_bytes())
        version = receipt["simulator"]
        spec = zlib.decompressobj()
        observed = spec.decompress(blob.read_bytes(), len(cases) * 432 + 1)
        require(spec.eof and not spec.unused_data, "extra or incomplete read stream")
    else:
        print("simulating", layout, phase, len(cases), "quartets", flush=True)
        folder.mkdir(parents=True, exist_ok=True)
        v = subprocess.run(["vvp", "-V"], capture_output=True, check=True, text=True)
        version = (v.stdout + v.stderr).splitlines()[0]
        with tempfile.TemporaryDirectory(dir=folder, ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            design.write(root, data)
            run_tool(cmd, root)
            output = run_tool(["vvp", "sim.vvp"], root).decode()
            require(
                output.splitlines().count(f"FINISHED {len(cases) * 4}") == 1,
                "completion",
            )
            require(
                all(
                    (root / name).read_bytes() == value for name, value in data.items()
                ),
                "input changed",
            )
            observed = (root / "observed.bin").read_bytes()
    require(len(observed) == 432 * len(cases), "wrong raw byte count")
    for i, (t, group) in enumerate(cases):
        corpus.evaluate(t, group, observed[432 * i : 432 * (i + 1)])
    require(version.startswith("Icarus Verilog runtime version "), "simulator")
    expected = {
        "schema": "sv-bypass-simulation-1",
        "approved": False,
        "physical": False,
        "decision": "HOLD",
        "phase": phase,
        "mode": layout,
        "forecast": design.FREEZE,
        "evidence": "functional_verilog",
        "simulator": version,
        "inputs": {key: digest(value) for key, value in data.items()},
        "targets": cases_hash,
        "compile": cmd,
        "quartets": len(cases),
        "commands": 4 * len(cases),
        "distinct_commands": len(set(data["program.txt"].splitlines())),
        "returned": digest(observed),
        "bytes": len(observed),
    }
    if not verify and not path.exists():
        design.write(
            folder,
            {blob.name: zlib.compress(observed, 9), path.name: formatted(expected)},
        )
    require(path.read_bytes() == formatted(expected), "record changed")
    require(zlib.decompress(blob.read_bytes()) == observed, "readback")
    print("checked", layout, phase, len(observed), digest(observed), flush=True)
    return observed


def run(folder, maps, layouts, verify):
    all_cases = list(corpus.cases())
    total = 0
    for layout in layouts:
        cases = [item for item in all_cases if item[0].mode == layout]
        require(cases, "missing target group")
        rtl, gate = [
            stage(folder / layout, layout, phase, maps, cases, verify)
            for phase in PHASES
        ]
        require(rtl == gate, "RTL and cell responses differ")
        total += len(rtl)
    if set(layouts) == set(design.MODES):
        require(total == 4536 * 432, "wrong population")
    print("Read bytes per implementation", total, "No hardware measurements.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--maps", type=Path, required=True)
    cli.add_argument("--mode", choices=design.MODES)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    run(args.folder, args.maps, [args.mode] if args.mode else design.MODES, args.check)
