#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Rebuild the iCEBreaker prototype from the actual TT design. Never programs it."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import demo

ROOT = Path(__file__).resolve().parents[1]
HERE = Path("fpga")
BUILD = Path("build/fpga")
TOP = "sv_icebreaker"
PCF = HERE / "icebreaker.pcf"
IMAGE = "silicon-verdict.bin"
SEED = 17
PUBLISHED = HERE / "evidence"
SNAPSHOT = [IMAGE, "route.json", "icetime.rpt", "frames.jsonl", "launch.csv"]
VECTORS = [(16, (0, 0, 255, 1)), (16, (0, 255, 0, 0)),
           (16, (92, 211, 85, 170)), (16, (1, 2, 255, 255))]
VECTORS += [(lane, (9, 254, 211, 92)) for lane in range(15)]


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources():
    core = sorted(Path("src").glob("*.v"))
    require(core, "TT RTL missing from src/")
    require(all(re.fullmatch(r"src/[A-Za-z0-9_.-]+\.v", str(p)) for p in core),
            "unsafe or unsupported RTL filename")
    rtl = core + [HERE / "bridge.v", HERE / "uart.v"]
    inputs = rtl + [PCF, HERE / "tb_uart.sv", HERE / "build.py",
                    HERE / "demo.py", HERE / "test_demo.py"]
    return rtl, {str(p): digest(p) for p in inputs}


def run(log, *args, output=None):
    print(f"[fpga] {log}", flush=True)
    log = BUILD / (log + ".log")
    # Some tool wrappers create user config directories. Contain them here,
    # using a relative path so checkouts containing spaces work too.
    env = {**os.environ, "HOME": str(BUILD / "home"), "LC_ALL": "C"}
    with log.open("w", encoding="utf-8") as err:
        stream = output.open("w", encoding="utf-8") if output else err
        try:
            result = subprocess.run(args, stdout=stream, stderr=err, env=env, timeout=10800)
        finally:
            if output:
                stream.close()
    result_text = log.read_text(encoding="utf-8", errors="replace")
    require(result.returncode == 0, f"{log} failed\n{result_text[-1800:]}")
    return result_text


def tools():
    versions = {}
    for tool, flag in [("yosys", "-V"), ("nextpnr-ice40", "--version"),
                       ("iverilog", "-V"), ("vvp", "-V")]:
        versions[tool] = run("version-" + tool, tool, flag).strip().splitlines()[0]
    # IceStorm has no shared version flag. Fingerprint each executable (and
    # its backing file under libexec when using the OSS CAD Suite wrappers).
    for tool in ["icepack", "iceunpack", "icetime", "icebox_vlog"]:
        location = shutil.which(tool)
        require(location, f"Missing {tool} in PATH")
        root = Path(location).resolve().parents[1]
        binary = root / "libexec" / tool
        versions[tool + "_sha256"] = digest(binary if binary.is_file() else Path(location))
        manifest = root / "share/manifest.json"
        if manifest.is_file():
            data = json.loads(manifest.read_text()).get("version", {})
            if isinstance(data, dict) and data.get("product") == "oss-cad-suite":
                versions["suite"] = data["package_name"]
    return versions


def check_records(records):
    require(len(records) == len(VECTORS), "wrong response count")
    for seq, (rec, (mode, vector)) in enumerate(zip(records, VECTORS), 4):
        packet = demo.request(seq, mode, vector)
        require(rec["request_hex"] == packet.hex(), f"wrong test input at frame {seq}")
        reply = bytes.fromhex(rec["reply_hex"])
        verdict = demo.evaluate(packet, reply)
        require(verdict["status"] == "ok", f"frame {seq} failed {verdict}")
        require(rec == dict(verdict, evidence="fpga_simulation"),
                f"unexpected or stale record at frame {seq}")


def check_trace(rows):
    # Just before edges 7 and 9 the bus must already hold F(old) and F(new).
    # Reading a final value twice would miss a failed transition test.
    old = (3 * 9 + 5 * 254) % 256
    new = (3 * 211 + 5 * 92) % 256
    controls = [1, 2, 3, 4, 5, 5, 6, 6, 0]
    inputs = [9, 254, 211, 92, 0, 0, 0, 0, 0]
    results = [0] * 6 + [old, old, new]
    expected = [[i + 1, inputs[i], controls[i] * 32 + 8, results[i]] for i in range(9)]
    require(rows == expected, f"isolated launch trace mismatch {rows}")


def simulate(name, inputs, trace=False):
    obj = BUILD / (name + ".vvp")
    opts = ["-DTRACE_CORE"] if trace else []
    run(name + "-compile", "iverilog", "-g2012", "-s", "tb_uart", *opts,
        "-o", obj, *inputs, HERE / "tb_uart.sv")
    log = run(name + "-sim", "vvp", "-i", obj)
    require(f"PASS {len(VECTORS)} UART requests" in log, "missing simulation completion")
    if trace:
        rows = [list(map(int, row.split()[1:])) for row in log.splitlines()
                if row.startswith("SAMPLE ")]
        check_trace(rows)
        (BUILD / "launch.csv").write_text(
            "pre_edge,ui_in,uio_in,uo_out\n" +
            "".join(",".join(map(str, row)) + "\n" for row in rows))
    records = []
    for row in log.splitlines():
        if row.startswith("FRAME "):
            _, sent, received = row.split()
            rec = demo.evaluate(bytes.fromhex(sent), bytes.fromhex(received))
            records.append(dict(rec, evidence="fpga_simulation"))
    check_records(records)
    return records


def write_frames(records):
    (BUILD / "frames.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in records))


def synchronizers():
    # Verify as mapped that both asynchronous pads feed exactly one receiving
    # flop and its output feeds only the second synchronizer. Check for a
    # single primary clock on all mapped flops. This is not a metastability model.
    top = json.loads((BUILD / "synth.json").read_text())["modules"][TOP]
    cells = top["cells"]
    clk = top["ports"]["CLK"]["bits"]
    for name, cell in cells.items():
        if cell["type"].startswith("SB_DFF"):
            require(cell["connections"]["C"] == clk, f"unexpected clock at {name}")
    chains = {}
    for pad in ["RX", "BTN_N"]:
        bit, = top["ports"][pad]["bits"]
        chain = []
        for _ in range(2):
            sinks = [(n, c, p) for n, c in cells.items()
                     for p, wires in c["connections"].items()
                     if c["port_directions"][p] == "input" and bit in wires]
            require(len(sinks) == 1, f"unexpected fanout at {pad}")
            name, cell, port = sinks[0]
            require(port == "D" and cell["type"] == "SB_DFF", f"bad synchronizer at {pad}")
            chain.append(name)
            bit, = cell["connections"]["Q"]
        chains[pad] = chain
    return chains


def normalize_route():
    # The route contains absolute tool installation paths. Retain project
    # paths and represent the standard library via Yosys's +/ convention.
    report = json.loads((BUILD / "route.raw.json").read_text())
    for path in report["critical_paths"]:
        for step in path["path"]:
            if "sources" in step:
                step["sources"] = [("+/" + s.split("/share/yosys/")[-1])
                                   if "/share/yosys/" in s else s for s in step["sources"]]
                require(not any(s.startswith("/") for s in step["sources"]),
                        "unrecognized absolute source path in timing report")
    (BUILD / "route.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")


def compatible_netlist(post):
    # IceStorm emits ANSI pins and then separate wire/reg declarations
    # for those pins. Rewrite the header alone in Verilog-1995 style so
    # both declarations are legal. Keep all cells and assignments intact.
    source = post.read_text()
    header = re.search(r"module sv_icebreaker \(([^;]+)\);", source)
    require(header, "missing decoded module")
    ports = re.findall(r"(input|output)\s+(\w+)\b", header[1])
    expected = {"CLK", "RX", "TX", "BTN_N", "LEDG_N", "LEDR_N"}
    require(len(ports) == 6 and {pin for _, pin in ports} == expected,
            f"unexpected decoded port set {ports}")
    rewritten = f"module {TOP} (" + ", ".join(pin for _, pin in ports) + ");\n"
    rewritten += "\n".join(f"{direction} {pin};" for direction, pin in ports)
    fixed = source[:header.start()] + rewritten + source[header.end():]
    clean = post.with_suffix(".sim.v")
    clean.write_text(fixed)
    return clean


def estimates(path):
    route = json.loads((path / "route.json").read_text())
    require(len(route["fmax"]) == 1, "expected one timed clock")
    clock, ratings = next(iter(route["fmax"].items()))
    require("CLK" in clock and ratings["constraint"] == 12 and ratings["achieved"] >= 12,
            "missing clock constraint or failed nextpnr timing")
    util = route["utilization"]
    require(util["SB_IO"]["used"] == 6, "expected six pins")
    report = (path / "icetime.rpt").read_text()
    raw = re.search(r"Total path delay:\s*([0-9.]+) ns \(([0-9.]+) MHz\)", report)
    require(raw and float(raw[2]) >= 12, "missing or failed icetime estimate")
    return dict(clock=clock, target_mhz=12, nextpnr_mhz=ratings["achieved"],
                icetime_mhz=float(raw[2]), icetime_ns=float(raw[1]),
                logic_cells=util["ICESTORM_LC"], pins=util["SB_IO"]["used"])


def check(path, inputs):
    result = json.loads((path / "summary.json").read_text())
    require(result["status"] == "built" and result["evidence"] == "fpga_implementation",
            "missing successful FPGA build")
    require(result["source_sha256"] == inputs, "source drift, rebuild the FPGA")
    require(result["artifact_sha256"] == {k: digest(path / k) for k in SNAPSHOT},
            "published artifact hash mismatch")
    require(result["estimates"] == estimates(path), "inconsistent timing summary")
    records = [json.loads(s) for s in (path / "frames.jsonl").read_text().splitlines()]
    check_records(records)
    trace = (path / "launch.csv").read_text().splitlines()
    require(trace[0] == "pre_edge,ui_in,uio_in,uo_out", "wrong pin trace header")
    check_trace([list(map(int, r.split(","))) for r in trace[1:]])
    require(result["verified_uart_frames"] == len(records), "wrong frame count")
    print(f"Verified {path} hashes, timing summaries and {len(records)} simulated replies")


def build(rtl, inputs):
    summary = BUILD / "summary.json"
    summary.write_text('{"status":"incomplete"}\n')
    versions = tools()
    records = simulate("rtl", rtl, trace=True)
    run("synth", "yosys", "-p",
        f"read_verilog {' '.join(map(str, rtl))}; "
        f"synth_ice40 -top {TOP} -json {BUILD}/synth.json; check -assert")
    chains = synchronizers()
    run("route", "nextpnr-ice40", "--up5k", "--package", "sg48", "--pcf", PCF,
        "--freq", "12", "--seed", str(SEED), "--threads", "1", "--Werror",
        "--json", BUILD / "synth.json", "--asc", BUILD / "routed.asc",
        "--report", BUILD / "route.raw.json")
    normalize_route()
    run("pack", "icepack", BUILD / "routed.asc", BUILD / IMAGE)
    unpacked = BUILD / "unpacked.asc"
    run("unpack", "iceunpack", BUILD / IMAGE, unpacked)
    repacked = BUILD / "repacked.bin"
    run("repack", "icepack", unpacked, repacked)
    require(digest(repacked) == digest(BUILD / IMAGE), "bitstream round trip failed")
    run("icetime", "icetime", "-d", "up5k", "-P", "sg48", "-p", PCF, "-i",
        "-c", "12", "-r", BUILD / "icetime.rpt", unpacked)
    timing = estimates(BUILD)
    post = BUILD / "reconstructed.v"
    run("extract", "icebox_vlog", "-s", "-d", "sg48", "-p", PCF, "-n", TOP,
        unpacked, output=post)
    require(simulate("bitstream", [compatible_netlist(post)]) == records, "post-pack response drift")
    write_frames(records)
    require(sources()[1] == inputs, "FPGA input changed during build")
    result = dict(status="built", evidence="fpga_implementation", top=TOP,
                  device="iCE40UP5K-SG48", board="iCEBreaker v1.0e", seed=SEED,
                  verified_uart_frames=len(records), tools=versions, estimates=timing,
                  synchronizers=chains,
                  source_sha256=inputs,
                  artifact_sha256={k: digest(BUILD / k) for k in SNAPSHOT},
                  checks=["RTL UART simulation", "Yosys check", "nextpnr placement and routing",
                          "IceStorm pack/unpack/repack", "icetime internal paths",
                          "reconstructed netlist UART simulation"],
                  board_tested=False)
    summary.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    check(BUILD, inputs)
    print(json.dumps(timing, sort_keys=True))


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sim", action="store_true", help="host and RTL UART regression only")
    mode.add_argument("--verify", action="store_true", help="verify checked-in evidence offline")
    mode.add_argument("--snapshot", action="store_true", help="refresh evidence from a verified build")
    args = parser.parse_args()
    rtl, inputs = sources()
    if args.verify:
        check(PUBLISHED, inputs)
    elif args.snapshot:
        check(BUILD, inputs)
        PUBLISHED.mkdir(exist_ok=True)
        for name in [*SNAPSHOT, "summary.json"]:
            shutil.copyfile(BUILD / name, PUBLISHED / name)
        check(PUBLISHED, inputs)
    else:
        (BUILD / "home").mkdir(parents=True, exist_ok=True)
        run("host", sys.executable, HERE / "test_demo.py", "-v")
        if args.sim:
            records = simulate("rtl", rtl, trace=True)
            print(f"Verified {len(records)} RTL UART replies")
        else:
            build(rtl, inputs)


if __name__ == "__main__":
    main()
