"""Measure registered SG13CMOS5L blocks and serial iCE40 fixtures."""

import json
import os
import shutil
import subprocess
import zlib
from base64 import b64encode

from benchmark.portability import flow as sv4
from manufacturing.records import digest, formatted, require

from . import blocks, model

BASE = model.ROOT
OUT = BASE.parents[1] / "build" / "trace"
REPORTS = OUT / "records"
PROOFS = (
    "SAT proof finished - no model found: SUCCESS!",
    "SAT proof finished - model found: FAIL!",
)
CORNERS = ("tt", "ff", "ss")
SEEDS = (11, 29, 47)
IMAGE = "ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07"


def size(n):
    return next(
        (w, h)
        for cap, w, h in (
            (24, 172800, 158760),
            (40, 230400, 200340),
            (56, 268800, 241920),
            (80, 316800, 287280),
        )
        if n <= cap
    )


def tool(args):
    p = subprocess.run(
        args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True, timeout=90
    )
    return p.stdout.decode().strip().splitlines()[0]


def run(folder, args, name, **extra):
    if args[0] != "openroad":
        return sv4.run(folder, args, name, script=BASE, **extra)
    # Same command, environment, cwd and log as the shared SV4 helper.
    # Scope the larger timeout to this study and this executable.
    env = dict(
        os.environ, SV4_SCRIPT=str(BASE), SV4_PDK=str(sv4.PDK), SV4_RCX=str(sv4.RULES)
    )
    env.update({"SV4_" + k.upper(): str(v) for k, v in extra.items()})
    path = folder / name
    with path.open("wb") as stream:
        result = subprocess.run(
            args,
            cwd=folder,
            env=env,
            stdout=stream,
            stderr=subprocess.STDOUT,
            timeout=2700,
            check=False,
        )
    report = path.read_text(errors="replace")
    if result.returncode:
        raise RuntimeError(
            f"{folder.name}/{name}: {result.returncode}\n" + report[-2500:]
        )
    return report


def timing(net, folder, mode, view):
    label = "extracted" if net == "routed.v" else "ideal"
    text = run(
        folder,
        ["sta", "-no_init", "-exit", str(BASE / "read.tcl")],
        "timing-" + view + ".log",
        net=net,
        lib=sv4.LIBS[view],
        control=mode,
        stage=label,
    )
    require("PORT_COMPLETE " + label in text, "STA incomplete")
    for stem in ("min", "max", "annotation", "setup", "limits"):
        path = folder / (stem + ".rpt")
        if path.exists():
            path.rename(folder / (view + "-" + path.name))


def formal(text):
    results = tuple(z.strip() for z in text.splitlines() if "SAT proof finished" in z)
    require(results == PROOFS, "proof or injected fault failed")
    return results


def simulation(n, op, job):
    (job / "serial.v").write_text(blocks.serial(n, op))
    (job / "tb.v").write_text(blocks.bench(n, op))
    (job / "reference.v").write_text(blocks.oracle(n, op))
    v = list(blocks.vectors(n, op))
    (job / "vectors.txt").write_text("".join(v))
    run(
        job,
        ["iverilog", "-g2012", "-s", "tb", "-o", "a.vvp", "dut.v", "serial.v", "tb.v"],
        "compile.log",
    )
    got = run(job, ["vvp", "a.vvp"], "rtl.log")
    require("PASS " + str(len(v)) + " words" in got, "failed RTL")
    (job / "source.ys").write_text("""read_verilog dut.v reference.v
prep -top compare -flatten
check -assert
sat -verify -prove wrong 0
sat -prove mutation 0
""")
    formal(run(job, ["yosys", "-Q", "-s", "source.ys"], "source.log"))
    return len(v)


def fpga(n, op, job):
    count = simulation(n, op, job)
    (job / "pins.pcf").write_text(blocks.PINS)
    (job / "ice.ys").write_text("""read_verilog dut.v serial.v
synth_ice40 -top serial -json chip.json
check -assert
stat
""")
    run(job, ["yosys", "-Q", "-s", "ice.ys"], "ice.log")
    paths = {}
    for seed in SEEDS:
        path = f"route-{seed}.json"
        run(
            job,
            [
                "nextpnr-ice40",
                "--up5k",
                "--package",
                "sg48",
                "--json",
                "chip.json",
                "--pcf",
                "pins.pcf",
                "--freq",
                "12",
                "--seed",
                str(seed),
                "--threads",
                "1",
                "--timing-allow-fail",
                "--report",
                path,
            ],
            f"seed-{seed}.log",
        )
        results = json.loads((job / path).read_bytes())
        require(len(results["fmax"]) == 1, "clock count")
        (clock,) = results["fmax"].values()
        require(clock["constraint"] == 12 and clock["achieved"] > 0, "estimate")
        paths[str(seed)] = [
            round(clock["achieved"] * 1000),
            results["utilization"]["ICESTORM_LC"]["used"],
        ]
    return {"simulated": count, "seeds_khz_lc": paths}


def synth(n, op, job):
    (job / "wrapper.v").write_text(blocks.bank(n, op))
    (job / "oracle.v").write_text(
        blocks.oracle(n, op, True).replace("module compare(", "module check(")
    )
    lib = os.path.relpath(sv4.LIBS["tt"], job)
    (job / "map.ys").write_text(f"""read_verilog dut.v
synth -top top -flatten -noabc
ltp -noff
write_json generic.json
read_liberty -lib -ignore_miss_func {lib}
abc -liberty {lib}
clean
check -assert
read_verilog wrapper.v
hierarchy -check -top wrapper
flatten
splitnets
opt_clean -purge
check -assert
stat -liberty {lib}
write_verilog -noattr -noexpr net.v
""")
    run(job, ["yosys", "-Q", "-s", "map.ys"], "map.log")
    sv4.prove(job, "net.v")
    for c in CORNERS:
        timing("net.v", job, blocks.spec(n, op), c)


def route(n, op, job, side):
    w, h = size(n)
    sub = job / side
    sub.mkdir()
    shutil.copy(job / "oracle.v", sub)
    extra = blocks.spec(n, op)
    text = run(
        sub,
        ["openroad", "-no_init", "-threads", "1", "-exit", str(BASE / "route.tcl")],
        "route.log",
        mirror=side,
        width=w / 1000,
        height=h / 1000,
        bits=n,
        control=extra,
    )
    require("PORT_COMPLETE " + side in text, "route")
    sv4.prove(sub, "routed.v")
    for c in CORNERS:
        timing("routed.v", sub, extra, c)


def archive(job):
    files = {}
    for f in sorted(job.rglob("*")):
        if not f.is_file() or f.suffix not in (
            ".txt",
            ".ys",
            ".log",
            ".v",
            ".spef",
            ".rpt",
            ".def",
            ".pcf",
            ".json",
        ):
            continue
        if f.name == "chip.json":
            continue
        files[str(f.relative_to(job))] = f.read_text(errors="strict")
    return files


def pack(job, info, stem):
    items = archive(job)
    body = json.dumps(items, sort_keys=True, separators=(",", ":")).encode()
    result = {
        "info": info,
        "size": len(body),
        "sha256": digest(body),
        "body": b64encode(zlib.compress(body, 6)).decode("ascii"),
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    with (REPORTS / (stem + ".json")).open("xb") as file:
        file.write(formatted(result))
    return len(body), len(result["body"])


def source(job, task):
    name = task["method"]
    n, op = task["width"], task["operation"]
    program = blocks.rtl(n, op, task["graph"])
    require(
        digest(program.encode()) == task["sha256"] and name in blocks.METHODS,
        "different input",
    )
    job.mkdir(parents=True, exist_ok=False)
    (job / "dut.v").write_text(program)
    return n, op


def notice(tag, msg):
    print(
        f"::{tag} title=Trace implementation::"
        + str(msg).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")[-960:],
        flush=True,
    )


def execute(task, stage, side=None):
    from . import inspect_run

    label = f"{task['operation']}-{task['width']}-{task['method']}-{stage}"
    if side:
        label += "-" + side
    job = OUT / "jobs" / label
    n, op = source(job, task)
    meta = {
        "schema": "sv-trace-implementation-1",
        "task": task,
        "stage": stage,
        "side": side,
        "physical": False,
        "approved": False,
        "yosys": tool(["yosys", "-V"]),
    }
    try:
        if stage == "fpga":
            meta.update(
                {
                    "simulator": tool(["iverilog", "-V"]),
                    "pnr": tool(["nextpnr-ice40", "--version"]),
                }
            )
            x = fpga(n, op, job)
            values = inspect_run.read_fpga(task, archive(job))
            require(x == values, "board evidence")
        else:
            meta.update(
                {
                    "container": IMAGE,
                    "road": tool(["openroad", "-version"]),
                    "sta": tool(["sta", "-version"]),
                }
            )
            synth(n, op, job)
            if side:
                route(n, op, job, side)
            values = inspect_run.read_asic(task, archive(job), side)
        meta.update(success=True, result=values)
    except Exception as e:
        meta.update(success=False, error=repr(e)[-1050:])
        notice("error", label + " " + repr(e))
        raise
    finally:
        raw, saved = pack(job, meta, label)
    physical = values.get("physical_estimate", {})
    short = {
        k: physical[k] for k in ("clean", "router_markers", "antenna") if k in physical
    }
    if physical:
        short["views"] = {
            k: [v["constrained"], v["hold_fs"], v["limits"], v["period_fs"]]
            for k, v in physical["timing"].items()
        }
    notice(
        "notice", f"{label} {raw} raw, {saved} encoded. " + str(short or values)[:395]
    )
    return meta
