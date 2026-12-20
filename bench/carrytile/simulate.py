"""Record full stopped scans on both assignments of one two-lane ASIC comparison."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from asic.carrytile import audit, delivery, stage
from characterization.library import CMOS, verify
from firmware import tile_capture
from manufacturing.records import formatted

from . import read
from .read import HERE, digest, require

STEPS = 489456
PROGRAM = "10c8f78c165ba126cdb1d2510fd04f3b1a812aa6a7e4be146a621309930b006b"
BENCH = "7e05c54927f35a052bcdfa108b8483eb549a0644a376606a306dbbba90b90bb9"
PASS = b"PASS pulses=61776 bytes=427680"
TOP = "tt_um_silicon_verdict"


def save(path, data):
    with path.open("xb") as fp:
        fp.write(data)


def stimulus():
    require(digest((HERE / "plan.md").read_bytes()) == read.PLAN, "plan changed")
    require(read.GROUPS == audit.PAIRS, "assignment order changed")
    require(
        stage.manifest() == stage.LOCK.read_bytes() and stage.TOP == TOP, "RTL changed"
    )
    steps = tile_capture.schedule()
    bench = (HERE / "stopped.sv").read_bytes()
    require(digest(steps) == PROGRAM and len(steps) == STEPS * 6, "step order changed")
    require(digest(bench) == BENCH, "bench changed")
    return {"steps.hex": steps, "stopped.sv": bench}


def sources(model, code, inputs):
    require(model in read.MODELS, "unknown circuit model")
    files = {**inputs, "chip.v": code}
    flags = ["-g2012", "-s", "tb", f"-DSTEPS={STEPS}"]
    if model == "alias":
        flags.append("-DSV_CARRY_LOGIC")
    else:
        flags.extend(["-DFUNCTIONAL", "-DSIM"])
        for name in ("sg13cmos5l_udp.v", "sg13cmos5l_stdcell.v"):
            files[name] = (CMOS / "verilog" / name).read_bytes()
    compile_cmd = [
        "iverilog",
        *flags,
        "-o",
        "chip.vvp",
        *(name for name in files if name.startswith("sg13")),
        "chip.v",
        "stopped.sv",
    ]
    run_cmd = ["vvp", "chip.vvp"]
    return files, {
        "sha256": {k: digest(v) for k, v in files.items()},
        "compile": compile_cmd,
        "run": run_cmd,
    }


def execute(folder, model, code, inputs):
    files, meta = sources(model, code, inputs)
    for name, data in files.items():
        save(folder / name, data)
    logs = {}
    for key, limit in (("compile", 900), ("run", 2700)):
        p = subprocess.run(
            meta[key], cwd=folder, capture_output=True, timeout=limit, check=False
        )
        logs[key] = {
            "return": p.returncode,
            "out": digest(p.stdout),
            "err": digest(p.stderr),
        }
        if p.returncode or (key == "run" and p.stdout.splitlines().count(PASS) != 1):
            raise ValueError(f"{model} {key} failed {(p.stdout + p.stderr)[-600:]!r}")
    require(
        all(data == (folder / k).read_bytes() for k, data in files.items()),
        "source changed",
    )
    return (folder / "banks.bin").read_bytes(), {**meta, "logs": logs}


def collect(pair, out, fetch=False):
    verify(fetch)
    inputs = stimulus()
    out.mkdir(parents=True, exist_ok=False)
    version = subprocess.run(["iverilog", "-V"], check=True, capture_output=True)
    for mode in read.GROUPS[pair]:
        print("Testing", mode, flush=True)
        rtl = stage.rtl(mode).encode()
        net = delivery.gates(mode, fetch)
        views = {}
        answers = {}
        for model in read.MODELS:
            code = net if model == "routed" else rtl
            with TemporaryDirectory(dir=out.parent, ignore_cleanup_errors=True) as tmp:
                data, meta = execute(Path(tmp), model, code, inputs)
            name = f"{mode}-{model}.bin"
            save(out / name, data)
            views[model] = {**meta, "answer": digest(data), "bytes": len(data)}
            answers[model] = data
            print(name, len(data), digest(data), flush=True)
        # Save every view before checking the digital prediction and cross-view agreement.
        meta = {
            "schema": "sv-stopped-tile-v1",
            "mode": mode,
            "physical": False,
            "approved": False,
            "decision": "HOLD",
            "plan": read.PLAN,
            "registration": read.REGISTRATION,
            "views": views,
            "tool": version.stdout.splitlines()[0].decode("ascii"),
        }
        save(out / (mode + ".json"), formatted(meta))
        reports = [read.analyze(v) for v in answers.values()]
        require(len(set(answers.values())) == 1, "models disagree")
        require(all(r == reports[0] for r in reports), "different summary")
        print(mode, json.dumps(read.brief(reports[0]), sort_keys=True), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pair", choices=read.GROUPS)
    cli.add_argument("--out", type=Path, default=Path("build/carryline-reports"))
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    collect(args.pair, args.out, args.fetch)
