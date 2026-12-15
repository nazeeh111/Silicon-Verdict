"""Build and test either mixed ASIC protocol on iCEBreaker. No board access."""

import argparse
import json
from pathlib import Path

import product_logic

import build as flow
from asic.mixed import design
from firmware import mixed
from manufacturing.records import digest, formatted, require

OUT = Path("build/fpga-mixed")
IMAGE = "silicon-verdict-mixed.bin"
FILES = (
    IMAGE,
    "route.json",
    "icetime.rpt",
    "frames.jsonl",
    "rtl-simulate.log",
    "decoded-simulate.log",
)
SOURCE = (
    "fpga/paired.py",
    "fpga/mixed.v",
    "fpga/mixed_tb.sv",
    "fpga/uart.v",
    "fpga/icebreaker.pcf",
    "fpga/build.py",
    "fpga/product_logic.py",
    "fpga/product-logic/equivalence.json",
    "fpga/product-logic/cells.v",
    "firmware/mixed.py",
    "asic/mixed/inputs.json",
    "asic/mixed/design.py",
)


def graph(mode):
    # Same RTL as the ASIC. Only standard-cell combinational modules are
    # replaced by the Boolean definitions used in the earlier FPGA proof.
    cells = Path("fpga/product-logic/cells.v").read_bytes()
    require(product_logic.source().startswith(cells), "cell library changed")
    body = design.rtl(mode)
    cfg = json.loads(design.LOCK.read_bytes())
    require(
        digest(design.LOCK.read_bytes()) == design.PIN
        and digest(body) == cfg["files"][mode]["src/project.v"],
        "unregistered ASIC source",
    )
    return cells + body


def invalid():
    good = mixed.vectors()[2]
    broken = [good[:-1] + bytes([good[-1] ^ 1])]
    for index, value in ((0, 212), (2, 4), (3, 16), (10, 15), (10, 254)):
        message = bytearray(good[:-1])
        message[index] = value
        broken.append(mixed.protect(bytes(message)))
    return broken


def bench():
    rows = [f"reject(96'h{r.hex()});" for r in invalid()]
    for j, r in enumerate(mixed.vectors()):
        rows.append(f"exchange(96'h{r.hex()},{102 + 2 * (j % 3)});")
    text = Path("fpga/mixed_tb.sv").read_text()
    require(text.count("// SEQUENCE") == 1, "test template")
    return text.replace("// SEQUENCE", "\n        ".join(rows)).encode()


def transcript(mode, text, rtl):
    requests = mixed.vectors()
    lines = text.splitlines()
    frames = [s.split()[1:] for s in lines if s.startswith("FRAME ")]
    require(
        len(frames) == len(requests) == 42
        and lines.count("PASS 42 requests") == 1
        and lines.count("CAUGHT read corruption") == int(rtl)
        and "FATAL" not in text
        and "/Users/" not in text
        and "/home/" not in text,
        "missing UART results",
    )
    rows = []
    for (req, ans), expected in zip(frames, requests, strict=True):
        r = bytes.fromhex(req)
        require(r == expected, "unexpected request")
        mixed.verify(mode, r, bytes.fromhex(ans))
        rows.append(
            {
                "evidence": "fpga_simulation",
                "layout": mode,
                "request": req,
                "reply": ans,
            }
        )
    return rows


def info(mode, dest):
    return {
        "schema": "sv-paired-board-1",
        "evidence": "fpga_implementation",
        "mode": mode,
        "physical": False,
        "approved": False,
        "device_tested": False,
        "timing_measurement": False,
        "clock_cycles": 43,
        "uart_frames": 42,
        "rejected_requests": 6,
        "duplicate_fault": True,
        "inputs": {k: flow.digest(Path(k)) for k in SOURCE},
        "registration": design.PIN,
        "rtl": digest(graph(mode)),
        "bench": digest(bench()),
        "seed": 17,
        "files": {k: flow.digest(dest / k) for k in FILES},
        "estimates": flow.estimates(dest),
    }


def verify(mode, dest):
    m = json.loads((dest / "summary.json").read_bytes())
    require(
        set(m["synchronizers"]) == {"RX", "BTN_N"}
        and all(len(set(v)) == 2 for v in m["synchronizers"].values()),
        "incomplete sync",
    )
    require(
        {k: v for k, v in m.items() if k not in ("synchronizers", "tools")}
        == info(mode, dest),
        "board record",
    )
    truth = mixed.frames(mode)
    require(
        [json.loads(line) for line in (dest / "frames.jsonl").read_text().splitlines()]
        == truth,
        "wrong corpus",
    )
    for k in ["rtl", "decoded"]:
        records = transcript(
            mode, (dest / (k + "-simulate.log")).read_text(), k == "rtl"
        )
        require(records == truth, "replay error")
    print(mode, m["uart_frames"], "frames", m["files"][IMAGE], m["estimates"])
    return m


def build(mode, dest):
    flow.BUILD = dest
    (dest / "home").mkdir(exist_ok=False, parents=True)
    versions = flow.tools()
    (dest / "design.v").write_bytes(graph(mode))
    (dest / "tb.sv").write_bytes(bench())
    files = [dest / "design.v", "fpga/uart.v", "fpga/mixed.v"]

    def test(tag, modules, trace):
        obj = dest / (tag + ".vvp")
        flow.run(
            tag + "-compile",
            "iverilog",
            "-g2012",
            "-s",
            "tb_uart",
            *(["-DTRACE_CORE"] if trace else []),
            "-o",
            obj,
            *modules,
            dest / "tb.sv",
        )
        text = flow.run(tag + "-simulate", "vvp", "-i", obj)
        return transcript(mode, text, trace)

    flow.run("lint", "verilator", "--lint-only", "--top-module", flow.TOP, *files)
    first = test("rtl", files, True)
    flow.run(
        "synth",
        "yosys",
        "-p",
        f"read_verilog {' '.join(map(str, files))}; synth_ice40 -top {flow.TOP} -json {dest}/synth.json; check -assert",
    )
    chains = flow.synchronizers()
    flow.run(
        "route",
        "nextpnr-ice40",
        "--up5k",
        "--package",
        "sg48",
        "--pcf",
        flow.PCF,
        "--freq",
        "12",
        "--seed",
        "17",
        "--threads",
        "1",
        "--Werror",
        "--json",
        dest / "synth.json",
        "--asc",
        dest / "routed.asc",
        "--report",
        dest / "route.raw.json",
    )
    flow.normalize_route()
    chip = dest / IMAGE
    asc = dest / "unpacked.asc"
    flow.run("pack", "icepack", dest / "routed.asc", chip)
    flow.run("unpack", "iceunpack", chip, asc)
    flow.run("repack", "icepack", asc, dest / "repacked.bin")
    require(
        chip.read_bytes() == (dest / "repacked.bin").read_bytes(),
        "different packed bytes",
    )
    flow.run(
        "timing",
        "icetime",
        "-d",
        "up5k",
        "-P",
        "sg48",
        "-p",
        flow.PCF,
        "-i",
        "-c",
        "12",
        "-r",
        dest / "icetime.rpt",
        asc,
    )
    decoded = dest / "decoded.v"
    flow.run(
        "extract",
        "icebox_vlog",
        "-s",
        "-d",
        "sg48",
        "-p",
        flow.PCF,
        "-n",
        flow.TOP,
        asc,
        output=decoded,
    )
    second = test("decoded", [flow.compatible_netlist(decoded)], False)
    require(first == second, "decoded mismatch")
    (dest / "frames.jsonl").write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in second)
    )
    report = dict(info(mode, dest), tools=versions, synchronizers=chains)
    (dest / "summary.json").write_bytes(formatted(report))
    return verify(mode, dest)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("layout", choices=mixed.ASSIGNMENTS)
    cli.add_argument("--verify", type=Path)
    cli.add_argument("--output", type=Path, default=OUT)
    a = cli.parse_args()
    if a.verify:
        verify(a.layout, a.verify)
    else:
        build(a.layout, a.output / a.layout)
