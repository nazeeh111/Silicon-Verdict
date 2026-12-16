"""iCEBreaker build, registered source identity and independent packed replay."""

import argparse
import json
import sys
from pathlib import Path

import build as flow

sys.path.insert(0, str(flow.ROOT))
from asic.fourway import delivery, stage
from firmware import fourway as fw
from manufacturing.records import digest, formatted, require

OUT = Path("build/fpga-fourway")
IMAGE = "silicon-verdict-fourway.bin"
FILES = (IMAGE, "route.json", "icetime.rpt", "serial.json", "summary.json")
INPUTS = (
    "fpga/fourway.py",
    "fpga/mixed.v",
    "fpga/mixed_tb.sv",
    "fpga/uart.v",
    "fpga/icebreaker.pcf",
    "fpga/build.py",
    "firmware/fourway.py",
    "asic/fourway/inputs.json",
    "asic/fourway/stage.py",
)


def replace(text, old, new):
    require(text.count(old) == 1, "unexpected bridge template " + old[:28])
    return text.replace(old, new)


def splice(text, left, right, insert):
    first = text.index(left)
    last = text.index(right, first)
    return text[:first] + insert + text[last:]


def bridge(mode):
    """Use the previously tested UART and duplicate scan, with a different preload sequence."""
    sample = Path("fpga/mixed.v").read_text()
    sample = replace(sample, "8'he6", "8'he7")
    sample = replace(sample, "8'h6e", "8'h7e")
    sample = replace(
        sample,
        "wire ordinary = override_slot == 8'hff;",
        "wire ordinary = lo == 8'hff;",
    )
    sample = replace(
        sample,
        "(ordinary || override_slot<15)",
        f"""
        ((ordinary && hi==0) || lo<15) &&
        mlo==8'd{fw.LAYOUT[mode]} && mhi==8'hc9 && override_slot==8'h5a""",
    )
    # Four redundant writes deliberately exercise different byte addresses.
    return splice(
        sample,
        "            0: begin ui=lo;",
        "            7: uio=8'h30;",
        """            0: begin ui=q; uio=8'h1f; end
            1: begin ui=q; uio=8'h12; end
            2: begin ui=q; uio=8'h13; end
            3: begin ui=q; uio=8'h16; end
            4: begin ui=q; uio=8'h1d; end
            5: begin ui=q; uio=8'h1e; end
            6: begin
                ui=ordinary ? q : hi;
                uio=ordinary ? 8'h1e : {4'h1,lo[3:0]};
            end
""",
    ).encode()


def invalid(mode):
    original = fw.requests(mode)[6]
    damaged = [original[:-1] + bytes([original[-1] ^ 1])]
    for i, v in (
        (0, 230),
        (2, 4),
        (3, 16),
        (4, 15),
        (5, 1),
        (6, fw.LAYOUT[mode] ^ 1),
        (7, 0),
        (10, 91),
    ):
        payload = bytearray(original[:-1])
        payload[i] = v
        case = fw.protect(bytes(payload))
        try:
            fw.decode(mode, case)
        except ValueError:
            damaged.append(case)
        else:
            raise ValueError("invalid frame accepted by oracle")
    return damaged


def bench(mode):
    tb = Path("fpga/mixed_tb.sv").read_text()
    for a, b in [
        ("8'h6e", "8'h7e"),
        ("2800000", "4200000"),
        ("fpga/paired.py", "fpga/fourway.py"),
        ("e602020fbaad09d06ef8ffbe", fw.requests(mode)[6].hex()),
    ]:
        tb = replace(tb, a, b)
    tb = splice(
        tb,
        "            0: begin command=64;",
        "            7: command=48;",
        """            0: begin command=31; value=request[8]; end
            1: begin command=18; value=request[8]; end
            2: begin command=19; value=request[8]; end
            3: begin command=22; value=request[8]; end
            4: begin command=29; value=request[8]; end
            5: begin command=30; value=request[8]; end
            6: begin
                command=request[4]==255 ? 30 : 16+request[4];
                value=request[4]==255 ? request[8] : request[5];
            end
""",
    )
    cases = [f"reject(96'h{r.hex()});" for r in invalid(mode)]
    cases.extend(
        f"exchange(96'h{req.hex()},{102 + 2 * (j % 3)});"
        for j, req in enumerate(fw.requests(mode))
    )
    return replace(tb, "// SEQUENCE", "\n        ".join(cases)).encode()


def controller(mode):
    require(
        digest(stage.INPUTS.read_bytes()) == delivery.INPUT
        and stage.INPUTS.read_bytes() == formatted(stage.registration()),
        "unregistered TT program",
    )
    return stage.rtl(mode).encode()


def transcript(mode, text, trace):
    rows = text.splitlines()
    expected = fw.records(mode)
    got = [row.split()[1:] for row in rows if row.startswith("FRAME ")]
    require(
        len(got) == len(expected) == 52
        and "FATAL" not in text
        and rows.count("PASS 52 requests") == 1
        and rows.count("CAUGHT read corruption") == int(trace),
        "incomplete protocol simulation",
    )
    for (tx, rx), wanted in zip(got, expected, strict=True):
        require(
            tx == wanted["request"] and rx == wanted["reply"],
            "different UART transcript",
        )
        fw.verify(mode, bytes.fromhex(tx), bytes.fromhex(rx))
    return got


def source(mode):
    return {
        "schema": "sv-four-ice-1",
        "layout": mode,
        "assignment": fw.LAYOUT[mode],
        "physical": False,
        "approved": False,
        "device_tested": False,
        "evidence": "fpga_implementation",
        "inputs": {name: flow.digest(Path(name)) for name in INPUTS},
        "verilog": {
            "chip": digest(controller(mode)),
            "bridge": digest(bridge(mode)),
            "tb": digest(bench(mode)),
        },
        "registration": delivery.INPUT,
        "count": 52,
        "rejected": len(invalid(mode)),
        "injected_duplicate_fault": True,
        "active_edges": 43,
        "uart_baud": 115200,
        "seed": 17,
    }


def validate(mode, dest):
    record = json.loads((dest / "summary.json").read_bytes())
    require(
        all(record[k] == v for k, v in source(mode).items())
        and record["files"]
        == {name: flow.digest(dest / name) for name in FILES if name != "summary.json"}
        and record["estimates"] == flow.estimates(dest),
        "implementation drift",
    )
    require(
        set(record["synchronizers"]) == {"BTN_N", "RX"}
        and all(len(set(x)) == 2 for x in record["synchronizers"].values()),
        "missing synchronizers",
    )
    doc = json.loads((dest / "serial.json").read_bytes())
    require(
        set(doc) == {"rtl", "decoded", "evidence"}
        and doc["evidence"] == "fpga_simulation"
        and transcript(mode, doc["rtl"], True)
        == transcript(mode, doc["decoded"], False),
        "simulation drift",
    )
    print("VERIFIED_FPGA", mode, record["files"][IMAGE], record["estimates"])
    return record


def build(mode, dest):
    flow.BUILD = dest
    (dest / "home").mkdir(parents=True, exist_ok=False)
    tools = flow.tools()
    run = flow.run
    for name, contents in (
        ("design.v", controller(mode)),
        ("bridge.v", bridge(mode)),
        ("tb.sv", bench(mode)),
    ):
        (dest / name).write_bytes(contents)
    files = [dest / "design.v", "fpga/uart.v", dest / "bridge.v"]

    def exercise(k, sources, trace):
        obj = dest / (k + ".vvp")
        run(
            k + "-compile",
            "iverilog",
            "-g2012",
            "-s",
            "tb_uart",
            *(["-DTRACE_CORE"] if trace else []),
            "-o",
            obj,
            *sources,
            dest / "tb.sv",
        )
        output = run(k + "-simulate", "vvp", "-i", obj)
        transcript(mode, output, trace)
        return output

    run("lint", "verilator", "--lint-only", "--top-module", flow.TOP, *files)
    rtl = exercise("rtl", files, True)
    run(
        "synth",
        "yosys",
        "-p",
        f"read_verilog {' '.join(map(str, files))}; synth_ice40 -top {flow.TOP} -json {dest}/synth.json; check -assert",
    )
    sync = flow.synchronizers()
    run(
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
    binary = dest / IMAGE
    asc = dest / "unpacked.asc"
    run("pack", "icepack", dest / "routed.asc", binary)
    run("unpack", "iceunpack", binary, asc)
    run("repack", "icepack", asc, dest / "again.bin")
    require(
        binary.read_bytes() == (dest / "again.bin").read_bytes(), "packed round trip"
    )
    run(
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
    post = dest / "decoded.v"
    run(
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
        output=post,
    )
    extracted = exercise("decoded", [flow.compatible_netlist(post)], False)
    (dest / "serial.json").write_bytes(
        formatted({"rtl": rtl, "decoded": extracted, "evidence": "fpga_simulation"})
    )
    report = {
        **source(mode),
        "tools": tools,
        "synchronizers": sync,
        "estimates": flow.estimates(dest),
        "files": {
            name: flow.digest(dest / name) for name in FILES if name != "summary.json"
        },
    }
    (dest / "summary.json").write_bytes(formatted(report))
    return validate(mode, dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=fw.POSITIONS)
    p.add_argument("--output", type=Path, default=OUT)
    p.add_argument("--verify", type=Path)
    p.add_argument("--export", type=Path)
    a = p.parse_args()
    if a.verify:
        validate(a.mode, a.verify)
    elif a.export:
        a.export.mkdir(parents=True, exist_ok=False)
        for n, v in (
            ("project.v", controller(a.mode)),
            ("bridge.v", bridge(a.mode)),
            ("tb.sv", bench(a.mode)),
        ):
            (a.export / n).write_bytes(v)
    else:
        build(a.mode, a.output / a.mode)
