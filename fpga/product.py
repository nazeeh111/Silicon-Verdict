"""Build the six-product iCEBreaker monitor, then recover and simulate its logic."""

import argparse
import json
from pathlib import Path

import demo
import product_logic

import build as flow
from firmware import mask
from manufacturing.records import digest, formatted, require

OUT = Path("build/fpga-product")
IMAGE = "silicon-verdict-products.bin"
INPUTS = (
    "fpga/product.py",
    "fpga/product.v",
    "fpga/product_logic.py",
    "firmware/mask.py",
    "fpga/uart.v",
    "fpga/icebreaker.pcf",
    "fpga/tb_uart.sv",
    "fpga/build.py",
    "fpga/demo.py",
    "fpga/product-logic/equivalence.json",
    "asic/product/records/implementation.json",
)
TRIALS = (
    (0, 0),
    (65535, 0),
    (259, 771),
    (2404, 19446),
    (258, 513),
    (65534, 65534),
    (257, 259),
    (0x5AA5, 2047),
    (0x80FF, 0x7F01),
)
FILES = (
    IMAGE,
    "route.json",
    "icetime.rpt",
    "frames.jsonl",
    "rtl-simulate.log",
    "decoded-simulate.log",
)


def sources():
    return {k: flow.digest(Path(k)) for k in INPUTS}


def corpus():
    cases = [(96 + n, mask.prepare(u, v)) for u, v in TRIALS for n in range(4)]
    cases.extend((112 + i, mask.prepare(21927, 19917)) for i in range(15))
    return cases


def frames():
    rows = []
    for tag, (mode, payload) in enumerate(corpus()):
        body = bytes([tag, mode, *payload])
        tx = demo.framed(b"\xd4" + body)
        rx = demo.framed(b"\x5d" + body + bytes(mask.expected(mode, payload)))
        rows.append(
            {
                "evidence": "fpga_simulation",
                "request_hex": tx.hex(),
                "reply_hex": rx.hex(),
            }
        )
    return rows


def bench():
    base = Path("fpga/tb_uart.sv").read_text()
    first = base.split("`ifdef TRACE_CORE")[0]
    require(first.count("reply[22] !== 8") == 1, "unknown packet checker")
    first = first.replace("reply[22] !== 8", "reply[22][7:3] !== 5'b10100")
    first = first.replace("8'hd3", "8'hd4").replace("8'h5c", "8'h5d")
    tasks = base[
        base.index("    task automatic exchange") : base.index("    initial begin")
    ]
    tasks = tasks.replace("reads != 16", "reads != 42").replace(
        "incorrect number of replays", "burst length"
    )
    trace = """
`ifdef TRACE_CORE
    integer reads=0;
    always @(posedge clk) if (dut.running) begin
        if (dut.step!==reads[5:0]) $fatal(1,"nonconsecutive step");
        case (reads)
          0,1: if (dut.uio!==64+reads || dut.ui!==request[3+reads]) $fatal(1,"word");
          2,3: if (dut.uio!==26+reads || dut.ui!==request[3+reads]) $fatal(1,"mask");
          4: if (dut.uio!==30 || dut.ui!==0) $fatal(1,"reference");
          5: if (request[2]>=112) begin
                if (dut.uio!==request[2]-96 || dut.ui!==90) $fatal(1,"override");
             end else if (dut.uio!==30 || dut.ui!==0) $fatal(1,"reference reload");
          6: if (dut.uio!==48 || dut.ui!==255) $fatal(1,"clear");
          7,8,9: if (dut.ui!==255 || dut.uio!==((reads+(request[2]>=112?2:request[2]-96)>=10)?47:48))
                $fatal(1,"incorrect pulse or data");
          default: if (dut.uio!==((reads-11)&15) || dut.ui!==255) $fatal(1,"read scan");
        endcase
        reads=reads+1;
    end
`endif
"""
    seq = [
        'initial begin repeat(2600000) @(posedge clk); $fatal(1,"timeout"); end',
        "initial begin button_reset(); silent=1;",
    ]
    for m in (95, 100, 111, 127, 255, 98, 99):
        seq.append(f"prepare(0,{m},32'h01020102);")
        if m == 98:
            seq.append("request[7]=request[7]^1;")
        if m == 99:
            seq.append(
                "request[0]=8'hd3; request[7]=0; for(i=0;i<7;i=i+1) request[7]=update(request[7],request[i]);"
            )
        seq.append(
            'send_request(); repeat(1800) @(negedge clk); if(red_n!==0) $fatal(1,"accepted fault"); button_reset();'
        )
    seq.append("silent=0;")
    for i, (m, v) in enumerate(corpus()):
        seq.append(
            f"clocks={102 + 2 * (i % 3)}; exchange({i},{m},32'h{bytes(v).hex()});"
        )
    seq.append("""`ifdef TRACE_CORE
      reads=0; prepare(255,98,32'h03010003);
      fork
        send_request();
        begin
          wait(dut.running && dut.step==27); @(negedge clk);
          force dut.result=8'h00;
          @(negedge clk); release dut.result;
          if (red_n!==0) $fatal(1,"missed duplicate mismatch");
          wait(!dut.running); #1;
          if (!dut.fault) $fatal(1,"lost monitor error");
          $display("CAUGHT read corruption");
        end
      join
      button_reset();
`endif
      $display("PASS %0d requests",frame_count); $finish;
    end
endmodule
`default_nettype wire
""")
    return first + trace + tasks + "\n".join(seq)


def transcript(text, trace):
    rows = frames()
    require(
        [l.split()[1:] for l in text.splitlines() if l.startswith("FRAME ")]
        == [[r["request_hex"], r["reply_hex"]] for r in rows]
        and text.splitlines().count(f"PASS {len(rows)} requests") == 1
        and ("CAUGHT read corruption" in text) == trace
        and "FATAL" not in text
        and "/Users/" not in text,
        "incomplete UART test",
    )


def verify(dest):
    m = json.loads((dest / "summary.json").read_bytes())
    rows = [json.loads(l) for l in (dest / "frames.jsonl").read_text().splitlines()]
    for k in ("rtl", "decoded"):
        transcript((dest / (k + "-simulate.log")).read_text(), k == "rtl")
    require(
        m["schema"] == "sv-product-board-1"
        and m["device_tested"] is m["timing_measurement"] is False
        and m["evidence"] == "fpga_implementation"
        and m["inputs"] == sources()
        and m["rtl"] == digest(product_logic.source())
        and m["bench"] == digest(bench().encode())
        and m["uart_frames"] == len(rows) == 51
        and m["clock_cycles"] == 42
        and m["rejected_requests"] == 7
        and m["duplicate_fault"] is True
        and m["seed"] == 17
        and m["files"] == {k: flow.digest(dest / k) for k in FILES}
        and m["estimates"] == flow.estimates(dest)
        and rows == frames(),
        "board record",
    )
    print(m["uart_frames"], "frames", m["files"][IMAGE], m["estimates"])
    return m


def build():
    dest = OUT
    flow.BUILD = dest
    (dest / "home").mkdir(exist_ok=True, parents=True)
    versions = flow.tools()
    src = sources()
    (dest / "tb.sv").write_text(bench())
    (dest / "design.v").write_bytes(product_logic.source())
    files = [dest / "design.v", "fpga/uart.v", "fpga/product.v"]
    ref = frames()

    def test(tag, modules, trace):
        target = dest / (tag + ".vvp")
        flow.run(
            tag + "-compile",
            "iverilog",
            "-g2012",
            "-s",
            "tb_uart",
            *(["-DTRACE_CORE"] if trace else []),
            "-o",
            target,
            *modules,
            dest / "tb.sv",
        )
        text = flow.run(tag + "-simulate", "vvp", "-i", target)
        transcript(text, trace)

    flow.run("lint", "verilator", "--lint-only", "--top-module", flow.TOP, *files)
    test("rtl", files, True)
    flow.run(
        "synth",
        "yosys",
        "-p",
        f"read_verilog {' '.join(map(str, files))}; "
        f"synth_ice40 -top {flow.TOP} -json {dest}/synth.json; check -assert",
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
        "bitstream round trip",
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
    test("decoded", [flow.compatible_netlist(decoded)], False)
    (dest / "frames.jsonl").write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in ref)
    )
    m = {
        "schema": "sv-product-board-1",
        "evidence": "fpga_implementation",
        "device_tested": False,
        "timing_measurement": False,
        "inputs": src,
        "rtl": flow.digest(dest / "design.v"),
        "bench": flow.digest(dest / "tb.sv"),
        "seed": 17,
        "uart_frames": len(ref),
        "clock_cycles": 42,
        "rejected_requests": 7,
        "duplicate_fault": True,
        "tools": versions,
        "synchronizers": chains,
        "estimates": flow.estimates(dest),
        "files": {k: flow.digest(dest / k) for k in FILES},
    }
    (dest / "summary.json").write_bytes(formatted(m))
    verify(dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify", type=Path)
    opt = p.parse_args()
    if opt.verify:
        verify(opt.verify)
    else:
        build()
