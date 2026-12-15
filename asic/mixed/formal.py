"""Prove the entire transition relation at mapped and routed register boundaries."""

import os
import re
from argparse import ArgumentParser
from pathlib import Path

from asic.accumulator.proof import DFF, LIB, ports
from benchmark.product import io

from . import design as d
from .design import TOP, digest, formatted, require, write

POSITIVE = tuple(
    [f"word{i}" for i in range(4)]
    + [f"filter{i}" for i in range(4)]
    + ["controller", "assembly"]
)
NEGATIVE = (
    "product_bit",
    "coefficient",
    "lane_mask",
    "inactive",
    "write_data",
    "status_bit",
    "echo",
    "drive",
    "port",
    "clock",
    "reset_line",
)


def canonical(name):
    s = name.strip().lstrip("\\")
    if m := re.fullmatch(r"lane_(8|9|10|11)\.b\[([0-7])\]", s):
        return f"q{m[1]}[{m[2]}]"
    if m := re.fullmatch(r"bank([0-3])\.(?:u|pins)\[([0-9]|1[0-5])\]", s):
        i, j = map(int, m.groups())
        return f"q{2 * i + j // 8}[{j % 8}]"
    if m := re.fullmatch(r"mask\[([0-9]|1[0-5])\]", s):
        j = int(m[1])
        return f"q{12 + j // 8}[{j % 8}]"
    return s


def registers(text):
    names = {f"q{k}[{j}]": 8 * k + j for k in range(15) for j in range(8)}
    names.update({f"count[{j}]": 120 + j for j in range(3)})
    names["extra"] = 123
    result = {}
    for cell, block in DFF.findall(text):
        p = ports(block)
        n = canonical(p["Q"])
        require(
            cell not in result and n in names, "undocumented or repeated state " + n
        )
        result[cell] = (names.pop(n), p)
    require(not names and len(result) == 124, "wrong register count")
    return result


def miter(mode, text):
    require(mode in d.MODES, "layout")
    state = registers(text)

    def detach(m):
        i, p = state[m[1]]
        return f"""assign {p["Q"]} = prior[{i}];
            assign found[{i}] = {p["D"]} ;
            assign clocks[{i}] = {p["CLK"]} ;
            assign resets[{i}] = {p["RESET_B"]} ;"""

    result = DFF.sub(detach, text)
    head = r"module\s+" + TOP + r"\s*\("
    require(
        len(re.findall(head, result))
        == result.count("input clk;")
        == result.count("endmodule")
        == 1,
        "netlist ports",
    )
    outputs = ",".join(POSITIVE + NEGATIVE)
    result = re.sub(head, "module " + TOP + "(prior," + outputs + ",", result)
    result = result.replace(
        "input clk;",
        f"""input clk;
    input [123:0] prior;
    output {outputs};
    wire [123:0] found,want,clocks,resets;
    wire [3:0] code = uio_in[7:4], ix = uio_in[3:0];
    wire [15:0] operand_mask = prior[111:96];""",
    )
    lines = []
    # Independent register positions. Preserve method identity across the swap.
    selection = (1, 0, 0, 1) if mode == "swapped" else (0, 1, 1, 0)
    for i, bit in enumerate(selection):
        lo = f"prior[{16 * i}+:8]"
        hi = f"prior[{16 * i + 8}+:8]"
        data = f"prior[{64 + 8 * i}+:8]"
        lines.extend(
            [
                f"wire [15:0] reference{i} = ({lo}*{hi}) ^ operand_mask;",
                f"wire [7:0] fir{i} = 37*ui_in+45*{data};",
                f"wire pulse_p{i} = code==2 && ix[{bit}];",
                f"wire pulse_f{i} = code==2 && ix[{bit + 2}];",
                f"assign word{i} = want[{16 * i}+:16]!=found[{16 * i}+:16];",
                f"assign filter{i} = want[{64 + 8 * i}+:8]!=found[{64 + 8 * i}+:8];",
            ]
        )
    answer = "{4'ha,prior[123:120]}"
    for i in range(15):
        off = 8 * i
        old = f"prior[{off}+:8]"
        address = f"(code==1 && ix=={i})"
        update = old
        if i < 8:
            address += f" || (code==4 && ix[0]=={i % 2})"
            update = f"pulse_p{i // 2} ? reference{i // 2}[{8 * (i % 2)}+:8] : {old}"
        elif i < 12:
            address += " || code==5"
            update = f"pulse_f{i - 8} ? fir{i - 8} : {old}"
        elif i == 14:
            update = (
                "code==2 ? {~prior[119],prior[118:116]^ui_in[6:4],ui_in[3:0]} : " + old
            )
        lines.append(
            f"assign want[{off}+:8]=!rst_n ? 0 : !ena ? {old} : ({address}) ? ui_in : {update};"
        )
        answer = f"ix=={i} ? {old} : " + answer
    lines.append(f"wire [7:0] expected_reply=ena ? ({answer}) : 0;")
    lines.append("""assign want[123:120]=!rst_n ? 0 : !ena ? prior[123:120] : code==3 ? 0 :
            code==2 ? {prior[123],prior[121:120],1'b1} : {1'b1,prior[122:120]};
    wire side_error=(uo_out!=expected_reply) || (|uio_out) || (|uio_oe) ||
            (clocks!={124{clk}}) || !(&resets);
    assign controller=(found[123:96]!=want[123:96]) || side_error;
    assign assembly= ((found!=want) || side_error) ^ (|{word0,word1,word2,word3,
               filter0,filter1,filter2,filter3,controller});
    wire fired=ena && rst_n && code==2;
    wire [7:0] wrong_filter=37*ui_in+44*prior[71:64];
    assign product_bit=fired && pulse_p0 && ((found[15:0]^16'h40)!=reference0);
    assign coefficient=fired && pulse_f0 && (found[71:64]!=wrong_filter);
    assign lane_mask=fired && pulse_p0 && (found[15:0]!=(reference0^operand_mask));
    assign inactive=fired && !pulse_f0 && found[71:64]!=fir0;
    assign write_data=ena && rst_n && code==1 && ix==12 && found[103:96]!=(ui_in^8'h10);
    assign status_bit=fired && found[120]!=1'b0;
    assign echo=fired && (found[119]==prior[119])==1'b0;
    assign drive=(uio_oe^8'h4)!=0;
    assign port=(uo_out^8'h80)!=expected_reply;
    assign clock=clocks[0]!=!clk;
    assign reset_line=!resets[0]!=1'b1;""")
    return result.replace("endmodule", "\n".join(lines) + "\nendmodule")


def program(folder, claim):
    require(claim in POSITIVE + NEGATIVE, "unknown claim")
    option = "-verify" if claim in POSITIVE else "-falsify"
    return f"""read_liberty -ignore_miss_func {os.path.relpath(LIB, folder)}
read_verilog -sv miter.v
prep -flatten -top {TOP}
check -assert
delete -output o:* w:{claim} %d
opt_clean -purge
sat {option} -prove {claim} 0 -show-inputs
"""


def prove(mode, text, folder):
    m = miter(mode, text)
    write(folder / "miter.v", m.encode())
    verdict = {}
    for claim in POSITIVE + NEGATIVE:
        write(folder / (claim + ".ys"), program(folder, claim).encode())
        log = io.run(
            folder, ["yosys", "-s", claim + ".ys"], claim + ".log", timeout=2700
        )
        status = (
            "no model found: SUCCESS!" if claim in POSITIVE else "model found: FAIL!"
        )
        require(
            log.count("SAT proof finished") == 1
            and "SAT proof finished - " + status in log,
            "SAT result",
        )
        verdict[claim] = "proved" if claim in POSITIVE else "counterexample"
        print(mode, claim, verdict[claim], flush=True)
    doc = {
        "mode": mode,
        "physical": False,
        "approved": False,
        "claims": verdict,
        "state_bits": 124,
        "network": digest(text.encode()),
        "library": digest(LIB.read_bytes()),
        "miter": digest(m.encode()),
    }
    write(folder / "summary.json", formatted(doc))
    return doc


def mapping(mode, out):
    d.emit(mode, out)
    lib = os.path.relpath(LIB, out)
    recipe = f"""read_liberty -lib -ignore_miss_func {lib}
read_verilog src/project.v
hierarchy -check -top {TOP}
synth -flatten -top {TOP} -noabc
dfflibmap -liberty {lib}
abc -liberty {lib}
clean
check -assert
stat -liberty {lib}
write_verilog -noattr -noexpr mapped.v
"""
    write(out / "map.ys", recipe.encode())
    log = io.run(out, ["yosys", "-s", "map.ys"], "map.log", timeout=1800)
    (area,) = re.findall(r"Chip area for module .*?:\s+([0-9.]+)", log)
    net = (out / "mapped.v").read_text()
    print(mode, area, len(net), flush=True)
    write(
        out / "map.json",
        formatted(
            {
                "mode": mode,
                "area_um2": area,
                "source": digest(d.rtl(mode)),
                "netlist": digest(net.encode()),
                "physical": False,
                "approved": False,
            }
        ),
    )
    return net


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=d.MODES)
    p.add_argument("out", type=Path)
    p.add_argument("--net", type=Path)
    p.add_argument("--map-only", action="store_true")
    a = p.parse_args()
    require(not a.net or not a.map_only, "use input or mapping")
    d.check()
    text = a.net.read_text() if a.net else mapping(a.mode, a.out)
    if not a.map_only:
        prove(a.mode, text, a.out / "proof")
