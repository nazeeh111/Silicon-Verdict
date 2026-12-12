#!/usr/bin/env python3
"""iCEBreaker functional vehicle for the one-tile accumulator. No phase measurement."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys

import build as flow
import demo
from build import digest, run, require, TOP, PCF

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from asic.accumulator.stage import stage, verilog

DEST = Path("build/fpga-accumulator")
SNAP = Path("fpga/accumulator-evidence")
IMAGE = "silicon-verdict-accumulator.bin"
FILES = (IMAGE, "frames.jsonl", "route.json", "icetime.rpt")
LOCK = Path("characterization/toggle/lock.json")
INPUTS = (
    "fpga/bridge.v",
    "fpga/uart.v",
    "fpga/build.py",
    "fpga/demo.py",
    "fpga/icebreaker.pcf",
    "fpga/tb_uart.sv",
    "fpga/accumulator.py",
    "scripts/designs.py",
    "scripts/chip.py",
    "data/selection.json",
    "asic/accumulator/stage.py",
    str(LOCK),
)
MODES = (*range(19, 24), *range(32, 47))


def corpus():
    trials = json.loads(LOCK.read_bytes())["trials"]
    require(
        digest(LOCK)
        == "7f60008ef48d69fa402cbe42611a1a2eec99f9120c0ba8950e0f70c585a8aa0b",
        "wrong test panel",
    )
    choices = [(mode, r["stimulus"]) for r in trials.values() for mode in (20, 21)]
    checks = [(mode, [249, 9, 17, 203]) for mode in (19, 22, 23, *range(32, 47))]
    return choices + checks


def wrapper():
    base = Path("fpga/bridge.v").read_text()
    a = base.index("    reg [7:0] ui;")
    b = base.index("    wire [7:0] result;")
    control = """    reg [7:0] ui, uio;
    wire separate = mode>=32 && mode<47;
    always @* begin
        ui = a0;
        uio = 8'h30;
        case (step)
            0: begin uio=8'h1f; ui=b0; end
            1: begin uio=separate ? {4'h1, mode[3:0]} : 8'h1f;
                     ui=separate ? b1 : b0; end
            2: begin uio=8'h30; ui=a0; end
            3: if (mode==22 || mode==23) uio=8'h2f;
            4: begin
                if (mode!=19) uio=(mode==23) ? 8'h00 : 8'h2f;
                if (mode!=20) ui=a1;
            end
            default: begin uio={4'h0,lane}; ui=8'd0; end
        endcase
    end

"""
    base = base[:a] + control + base[b:]
    for src, dst in [
        ("fresh eight-edge", "fresh five-edge"),
        ("mode < 15 || mode == 16", "(mode >= 19 && mode <= 23) || separate"),
        ("if (step == 8) begin", "if (step == 5) begin"),
        ("the eighth capture", "the captured byte"),
    ]:
        require(base.count(src) == 1, "bridge contract changed")
        base = base.replace(src, dst)
    return base


def packet(tag, mode, v):
    require(
        type(tag) is int
        and 0 <= tag <= 255
        and type(mode) is int
        and mode in MODES
        and len(v) == 4
        and all(type(x) is int and 0 <= x < 256 for x in v),
        "invalid request",
    )
    return demo.framed(bytes([211, tag, mode, *v]))


def expected(tag, mode, v):
    packet(tag, mode, v)
    a, b, c, d = v

    def evaluate(i, x, y):
        return (
            x
            if i == 0
            else x ^ y
            if i in (1, 14)
            else x + y
            if i < 8
            else 3 * x + 5 * y
        ) & 255

    state = [b] * 15
    if mode >= 32:
        state[mode - 32] = d
    if mode in (20, 22, 23):
        state = [evaluate(k, a, n) for k, n in enumerate(state)]
    if mode in (21, 22) or mode >= 32:
        state = [evaluate(k, c, n) for k, n in enumerate(state)]
    status = {19: 160, 22: 163, 23: 169}.get(mode, 161)
    return demo.framed(bytes([92, tag, mode, *v, *state, status]))


def testbench():
    template = Path("fpga/tb_uart.sv").read_text()
    first = template.split("`ifdef TRACE_CORE")[0]
    require(first.count("reply[22] !== 8") == 1, "UART checker changed")
    first = first.replace(
        "reply[22] !== 8",
        "reply[22] !== (request[2]==19 ? 160 : request[2]==22 ? 163 : request[2]==23 ? 169 : 161)",
    )
    monitor = """
`ifdef TRACE_CORE
    integer reads=0, edge_index=0;
    always @(posedge clk) begin
      if (dut.running) begin
        if (dut.step!==edge_index) $fatal(1,"sequence");
        case (edge_index)
          0: if (dut.ui!==request[4] || dut.uio!==31) $fatal(1,"broadcast");
          1: if (request[2]>=32) begin
            if (dut.uio!==(request[2]-16) || dut.ui!==request[6]) $fatal(1,"lane");
          end else if (dut.ui!==request[4] || dut.uio!==31) $fatal(1,"reload");
          2: if (dut.uio!==48 || dut.ui!==request[3]) $fatal(1,"arm");
          3: if (dut.uio!==((request[2]==22 || request[2]==23)?47:48) ||
                 dut.ui!==request[3]) $fatal(1,"first operand");
          4: if (dut.uio!==(request[2]==19 ? 48 : request[2]==23 ? 0 : 47) ||
                 dut.ui!==(request[2]==20 ? request[3] : request[5])) $fatal(1,"second operand");
          5: begin if(dut.uio!==reads) $fatal(1,"address"); reads=reads+1; end
          default: $fatal(1,"extra pulse");
        endcase
        edge_index=edge_index+1;
      end else edge_index=0;
    end
`endif
"""
    tasks = template[
        template.index("    task automatic exchange") : template.index(
            "    initial begin"
        )
    ]
    seq = [
        'initial begin repeat (1600000) @(posedge clk); $fatal(1,"timeout"); end',
        "initial begin button_reset(); silent=1;",
    ]
    for mode in (18, 24, 47, 19):
        seq.append(f"prepare(0,{mode},32'h12345678);")
        if mode == 19:
            seq.append("request[7]=request[7]^1;")
        seq.append(
            'send_request();repeat(1800) @(negedge clk); if(red_n!==0) $fatal(1,"accepted fault"); button_reset();'
        )
    seq.append("silent=0;")
    for index, (mode, v) in enumerate(corpus()):
        seq.append(
            f"clocks={102 + 2 * (index % 3)}; exchange({index},{mode},32'h{bytes(v).hex()});"
        )
    seq += [
        ' $display("PASS %0d requests", frame_count); $finish;',
        "end",
        "endmodule",
        "`default_nettype wire\n",
    ]
    return first + monitor + tasks + "\n".join(seq)


def entries():
    return [
        dict(
            evidence="fpga_simulation",
            request_hex=packet(i, m, v).hex(),
            reply_hex=expected(i, m, v).hex(),
        )
        for i, (m, v) in enumerate(corpus())
    ]


def sim(tag, sources, trace):
    out = DEST / (tag + ".vvp")
    run(
        tag + "-compile",
        "iverilog",
        "-g2012",
        "-s",
        "tb_uart",
        *(["-DTRACE_CORE"] if trace else []),
        "-o",
        out,
        *sources,
        DEST / "tb.sv",
    )
    text = run(tag + "-run", "vvp", "-i", out)
    seen = [x.split()[1:] for x in text.splitlines() if x.startswith("FRAME ")]
    golden = [[r["request_hex"], r["reply_hex"]] for r in entries()]
    require(
        seen == golden and f"PASS {len(golden)} requests" in text,
        "response mismatch in " + tag,
    )
    return seen


def sources():
    return {k: digest(Path(k)) for k in INPUTS}


def check(folder):
    from hashlib import sha256

    doc = json.loads((folder / "summary.json").read_bytes())
    require(
        doc["schema"] == "sv-accumulator-ice40-v1"
        and doc["evidence"] == "fpga_implementation"
        and doc["device_tested"] is doc["measured_lead"] is False
        and doc["source_sha256"] == sources()
        and doc["rtl_sha256"] == sha256(verilog().encode()).hexdigest()
        and doc["artifacts"] == {k: digest(folder / k) for k in FILES}
        and doc["uart_frames"] == len(entries())
        and doc["pins"] == flow.estimates(folder),
        "wrong image evidence",
    )
    raw = (folder / "frames.jsonl").read_text().splitlines()
    require(
        [json.loads(row) for row in raw] == entries(), "invalid reference transcript"
    )
    print(
        "Verified", doc["artifacts"][IMAGE], doc["uart_frames"], "frames", doc["pins"]
    )
    return doc


def build():
    flow.BUILD = DEST
    (DEST / "home").mkdir(parents=True, exist_ok=True)
    inputs = sources()
    staged = (stage("area") / "src/project.v").relative_to(ROOT)
    (DEST / "bridge.v").write_text(wrapper())
    (DEST / "tb.sv").write_text(testbench())
    rtl = [staged, Path("fpga/uart.v"), DEST / "bridge.v"]
    versions = flow.tools()
    run("lint", "verilator", "--lint-only", "--top-module", TOP, *rtl)
    expected_frames = sim("rtl", rtl, True)
    run(
        "synth",
        "yosys",
        "-p",
        f"read_verilog {' '.join(map(str, rtl))}; "
        f"synth_ice40 -top {TOP} -json {DEST}/synth.json; check -assert",
    )
    chains = flow.synchronizers()
    run(
        "route",
        "nextpnr-ice40",
        "--up5k",
        "--package",
        "sg48",
        "--pcf",
        PCF,
        "--freq",
        "12",
        "--seed",
        "17",
        "--threads",
        "1",
        "--Werror",
        "--json",
        DEST / "synth.json",
        "--asc",
        DEST / "routed.asc",
        "--report",
        DEST / "route.raw.json",
    )
    flow.normalize_route()
    run("pack", "icepack", DEST / "routed.asc", DEST / IMAGE)
    asc = DEST / "unpacked.asc"
    run("unpack", "iceunpack", DEST / IMAGE, asc)
    run("repack", "icepack", asc, DEST / "repacked.bin")
    require(
        (DEST / IMAGE).read_bytes() == (DEST / "repacked.bin").read_bytes(),
        "round trip",
    )
    run(
        "timing",
        "icetime",
        "-d",
        "up5k",
        "-P",
        "sg48",
        "-p",
        PCF,
        "-i",
        "-c",
        "12",
        "-r",
        DEST / "icetime.rpt",
        asc,
    )
    timing = flow.estimates(DEST)
    path = DEST / "decoded.v"
    run(
        "extract",
        "icebox_vlog",
        "-s",
        "-d",
        "sg48",
        "-p",
        PCF,
        "-n",
        TOP,
        asc,
        output=path,
    )
    require(
        sim("decoded", [flow.compatible_netlist(path)], False) == expected_frames,
        "decoded behavior",
    )
    (DEST / "frames.jsonl").write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in entries())
    )
    require(inputs == sources(), "changed sources")
    meta = dict(
        schema="sv-accumulator-ice40-v1",
        source_sha256=inputs,
        rtl_sha256=digest(staged),
        evidence="fpga_implementation",
        device_tested=False,
        measured_lead=False,
        uart_frames=len(expected_frames),
        synchronizers=chains,
        seed=17,
        pins=timing,
        tools=versions,
        artifacts={k: digest(DEST / k) for k in FILES},
    )
    (DEST / "summary.json").write_text(
        json.dumps(meta, sort_keys=True, indent=2) + "\n"
    )
    check(DEST)


def record(port, device, output):
    meta = check(SNAP)
    require(re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", device), "use a board pseudonym")
    with output.open("x") as stream, demo.uart(port) as fd:
        for i, (mode, values) in enumerate(corpus()):
            tx = packet(i, mode, values)
            rx = demo.transact(fd, tx)
            stream.write(
                json.dumps(
                    dict(
                        evidence="declared_fpga_serial",
                        device_id=device,
                        image_sha256=meta["artifacts"][IMAGE],
                        request_hex=tx.hex(),
                        reply_hex=rx.hex(),
                    )
                )
                + "\n"
            )
            stream.flush()
            require(rx == expected(i, mode, values), "unexpected board reply")


if __name__ == "__main__":
    os.chdir(ROOT)
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--build", action="store_true")
    g.add_argument("--snapshot", action="store_true")
    g.add_argument("--verify", action="store_true")
    g.add_argument("--port")
    p.add_argument("--device")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if a.verify:
        check(SNAP)
    elif a.snapshot:
        check(DEST)
        SNAP.mkdir(parents=True, exist_ok=True)
        for name in (*FILES, "summary.json"):
            require(
                not (SNAP / name).exists()
                or (SNAP / name).read_bytes() == (DEST / name).read_bytes(),
                "existing image differs",
            )
        for name in (*FILES, "summary.json"):
            shutil.copyfile(DEST / name, SNAP / name)
        check(SNAP)
    elif a.port:
        require(a.device and a.out, "include --device NAME and --out NEW_FILE")
        record(a.port, a.device, a.out)
    else:
        build()
