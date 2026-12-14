"""Prove the input, state and output relation of the complete feedback macro."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from characterization.library import CMOS, verify
from manufacturing.records import digest, require
from manufacturing.prove import DFF
from .stage import OUT, TOP, stage

LIB = CMOS / "lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"
FAULTS = ("data", "clock", "reset", "reply", "monitor")


def ports(block):
    pairs = re.findall(r"\.(\w+)\(([^()]*)\)", block)
    require(
        len(pairs) == 4 and {x[0] for x in pairs} == {"D", "CLK", "RESET_B", "Q"},
        "unexpected flop",
    )
    return dict(pairs)


def canonical(wire):
    m = re.fullmatch(r"lane_(\d+)\.b\[([0-7])\]", wire)
    return f"q{m[1]}[{m[2]}]" if m else wire


def state_map(text):
    expected = {f"q{k}[{j}]": k * 8 + j for k in range(15) for j in range(8)}
    expected.update({f"count[{j}]": 120 + j for j in range(3)})
    expected["extra"] = 123
    pins = {}
    for name, config in DFF.findall(text):
        p = ports(config)
        q = p["Q"].strip().lstrip("\\")
        q = canonical(q)
        require(
            name not in pins and q in expected, "unrecognized or merged register " + q
        )
        pins[name] = (expected.pop(q), p)
    require(not expected and len(pins) == 124, "missing state elements")
    return pins


def harness(text, *, expression=None):
    pins = state_map(text)

    def cut(match):
        index, p = pins[match[1]]
        return (
            f"assign {p['Q']} = prior[{index}]; assign observed[{index}] = {p['D']} ;\n"
            f"assign ck[{index}] = {p['CLK']} ; assign rb[{index}] = {p['RESET_B']} ;"
        )

    raw = DFF.sub(cut, text)
    head = re.compile(r"module\s+" + TOP + r"\s*\(")
    require(
        len(head.findall(raw))
        == raw.count("input clk;")
        == raw.count("endmodule")
        == 1,
        "netlist header",
    )
    all_bad = "bad," + ",".join("corrupt_" + fault for fault in FAULTS)
    raw = head.sub("module " + TOP + "(prior," + all_bad + ",", raw)
    raw = raw.replace(
        "input clk;",
        f"""input clk;
    input [123:0] prior;
    output {all_bad};
    wire [123:0] observed, want, ck, rb;
    wire [3:0] cmd_test=uio_in[7:4], addr_test=uio_in[3:0];""",
    )
    # Arithmetic reference is written independently of the structural source.
    code = []
    reply = "{4'ha,prior[123:120]}"
    for i in range(15):
        q = f"prior[{8 * i}+:8]"
        answer = (
            "ui_in"
            if i == 0
            else f"ui_in ^ {q}"
            if i in (1, 14)
            else f"ui_in + {q}"
            if i < 8
            else f"ui_in * 8'd3 + {q} * 8'd5"
        )
        if expression is not None and 2 <= i <= 13:
            answer = expression(i, q)
        code.append(f"wire [7:0] expected_{i}={answer};")
        code.append(f"""assign want[{i * 8}+:8]=!rst_n ? 8'd0 :
            !ena ? {q} : cmd_test==2 ? expected_{i} :
            (cmd_test==1 && (addr_test==15 || addr_test=={i})) ? ui_in : {q};""")
        reply = f"addr_test=={i} ? {q} : " + reply
    code.append("wire [7:0] reply= " + reply + ";")
    code.append("""assign want[123:120]=!rst_n ? 4'd0 : !ena ? prior[123:120] :
       cmd_test==3 ? 4'd0 : cmd_test==2 ? {prior[123],prior[121:120],1'b1} :
       {1'b1,prior[122:120]};
    wire [7:0] expected_reply=ena ? reply : 8'd0;
    assign bad=(want!=observed) || uo_out!=expected_reply || uio_oe!=0 || uio_out!=0
              || ck!={124{clk}} || !(&rb);
    assign corrupt_data=((observed ^ (124'd1<<31))!=want);
    assign corrupt_clock=((ck ^ 124'd1)!={124{clk}});
    assign corrupt_reset=!(&(rb ^ 124'd1));
    assign corrupt_reply=((uo_out ^ 8'd32)!=expected_reply);
    assign corrupt_monitor=((observed ^ (124'd1<<120))!=want);""")
    return raw.replace("endmodule", "\n".join(code) + "\nendmodule")


def prove(text, dest, *, expression=None):
    dest.mkdir(parents=True, exist_ok=True)
    h = harness(text, expression=expression)
    f = dest / "miter.v"
    f.write_text(h)
    body = [
        "read_liberty -ignore_miss_func " + os.path.relpath(LIB, dest),
        "read_verilog -sv miter.v",
        "prep -flatten -top " + TOP,
        "check -assert",
        "sat -verify -prove bad 0 -show-inputs",
    ]
    body.extend("sat -falsify -prove corrupt_" + fault + " 0" for fault in FAULTS)
    (dest / "proof.ys").write_text("\n".join(body) + "\n")
    log = dest / "proof.log"
    with log.open("w") as out:
        result = subprocess.run(
            ["yosys", "-s", "proof.ys"],
            cwd=dest,
            stdout=out,
            stderr=subprocess.STDOUT,
            timeout=900,
        )
    s = log.read_text()
    require(
        result.returncode == 0
        and s.count("SAT proof finished - no model found: SUCCESS!") == 1
        and s.count("SAT proof finished - model found: FAIL!") == len(FAULTS),
        "missing proof or counterexample\n" + s[-600:],
    )
    record = {
        "layout_netlist": digest(text.encode()),
        "harness": digest(h.encode()),
        "liberty": digest(LIB.read_bytes()),
        "arbitrary_prior_bits": 124,
        "next_state": "proved",
        "outputs_and_control": "proved",
        "faults_rejected": list(FAULTS),
    }
    (dest / "proof.json").write_text(
        json.dumps(record, sort_keys=True, indent=2) + "\n"
    )
    return record


def mapping(dest, *, expression=None, checker=None):
    lib = os.path.relpath(LIB, dest)
    source = (dest / "src/project.v").read_bytes()
    recipe = [
        "read_verilog src/project.v",
        "hierarchy -check -top " + TOP,
        "synth -flatten -top " + TOP + " -noabc",
        "dfflibmap -liberty " + lib,
        "abc -liberty " + lib,
        "clean",
        "read_liberty -lib -ignore_miss_func " + lib,
        "check -assert",
        "stat -liberty " + lib,
        "write_verilog -noattr -noexpr mapped.v",
    ]
    (dest / "map.ys").write_text("\n".join(recipe) + "\n")
    subprocess.run(
        ["yosys", "-ql", "map.log", "map.ys"], cwd=dest, check=True, timeout=300
    )
    (area,) = re.findall(
        r"Chip area for module .*?:\s+([0-9.]+)", (dest / "map.log").read_text()
    )
    mapped = (dest / "mapped.v").read_text()
    record = (prove(mapped, dest / "map-proof", expression=expression) if checker is None
              else checker(mapped, dest / "map-proof"))
    return dict(
        record,
        area_um2=float(area),
        evidence="mapped_gate_model",
        source=digest(source),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--routed", type=Path)
    args = p.parse_args()
    verify()
    result = (
        prove(args.routed.read_text(), OUT / "route-proof")
        if args.routed
        else mapping(stage("area"))
    )
    print(json.dumps(result, sort_keys=True, indent=2))
