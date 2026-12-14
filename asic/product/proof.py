"""Universal next-state and readback proof on the intact gate logic between state ports."""

import os
import re
from concurrent.futures import ThreadPoolExecutor

from asic.accumulator.proof import DFF, LIB, ports
from benchmark.product import io
from benchmark.product.sources import dump, need, put, sha

from .device import TOP

PARTS = [*(f"lane{i}" for i in range(6)), "controller", "assembly"]
NEGATIVE = [
    "corrupt_data",
    "corrupt_write",
    "corrupt_mask",
    "corrupt_status",
    "corrupt_reply",
    "corrupt_enable",
    "corrupt_clock",
    "corrupt_reset",
]


def register_map(source):
    names = {f"q{i}[{j}]": 8 * i + j for i in range(15) for j in range(8)}
    names.update({f"count[{j}]": 120 + j for j in range(3)})
    names["extra"] = 123
    result = {}
    for name, body in DFF.findall(source):
        pins = ports(body)
        w = pins["Q"].strip().lstrip("\\")
        m = re.fullmatch(r"bank([0-5])\.(?:u|pins)\[(\d+)\]", w)
        if m:
            i, j = map(int, m.groups())
            need(0 <= j < 16, "unexpected register alias")
            w = f"q{2 * i + j // 8}[{j % 8}]"
        elif (m := re.fullmatch(r"mask\[([0-9]|1[0-5])\]", w)) is not None:
            # The released RTL names the concatenation {q13, q12} "mask".
            # Translate just that bus. The arbitrary-state miter still checks
            # every bit, independent write, output and clock on the routed graph.
            offset = int(m[1])
            w = f"q{12 + offset // 8}[{offset % 8}]"
        need(w in names and name not in result, "unrecognized state " + w)
        result[name] = (names.pop(w), pins)
    need(not names and len(result) == 124, "wrong register bank")
    return result


def miter(source):
    registers = register_map(source)

    def detach(m):
        i, w = registers[m[1]]
        return (
            f"assign {w['Q']} = prior[{i}]; assign next_state[{i}]={w['D']} ;\n"
            f"assign ck[{i}]={w['CLK']} ; assign rb[{i}]={w['RESET_B']} ;"
        )

    raw = DFF.sub(detach, source)
    head = r"module\s+" + TOP + r"\s*\("
    names = ",".join(PARTS + NEGATIVE)
    need(
        len(re.findall(head, raw))
        == raw.count("input clk;")
        == raw.count("endmodule")
        == 1,
        "gate header",
    )
    raw = re.sub(head, "module " + TOP + "(prior," + names + ",", raw)
    raw = raw.replace(
        "input clk;",
        f"""input clk;
   input [123:0] prior;
   output {names};
   wire [123:0] next_state,want,ck,rb;
   wire [3:0] op = uio_in[7:4], index = uio_in[3:0];
   wire [15:0] m = prior[111:96];
""",
    )
    body = []
    for i in range(6):
        body.append(
            f"wire [15:0] ref{i}=(prior[{16 * i}+:8]*prior[{16 * i + 8}+:8])^m;"
        )
    reply = "{4'ha,prior[123:120]}"
    for i in range(15):
        offs = 8 * i
        q = f"prior[{offs}+:8]"
        update = q
        load = f"(op==1 && index=={i})"
        if i < 12:
            load += f" || (op==4 && uio_in[0]=={i % 2})"
            update = f"ref{i // 2}[{8 * (i % 2)}+:8]"
        elif i == 14:
            update = "{ui_in[7:4]^prior[119:116],ui_in[3:0]}"
        body.append(
            f"assign want[{offs}+:8]=!rst_n ? 8'd0 : !ena ? {q} : op==2 ? {update} : ({load}) ? ui_in : {q};"
        )
        reply = f"(index=={i}) ? {q} : " + reply
    body.append("wire [7:0] answer = ena ? (" + reply + ") : 8'b0;")
    body.append("""assign want[123:120] = !rst_n ? 0 : !ena ? prior[123:120] : op==3 ? 0 :
        op==2 ? {prior[123],prior[121:120],1'b1} : {1'b1,prior[122:120]};
    wire aux = (uo_out!=answer) || (|uio_out) || (|uio_oe) || (ck!={124{clk}}) || !(&rb);
    assign controller = (want[123:96]!=next_state[123:96]) || aux;
    assign corrupt_data = next_state[15] == want[15];
    assign corrupt_write = (ena && rst_n && op==4 && !index[0]) && (next_state[32]==ui_in[0]);
    assign corrupt_mask = (op==2 && rst_n && ena) && (next_state[98]==prior[98]);
    assign corrupt_status = (ena && rst_n && op==2) && (next_state[120]==1'b1);
    assign corrupt_reply = (uo_out ^ 8'h40)!=answer;
    assign corrupt_enable = (uio_oe ^ 8'h04)!=0;
    assign corrupt_clock = (ck[0] != !clk);
    assign corrupt_reset = (!rb[0]) != 1'b1;""")
    for i in range(6):
        body.append(f"assign lane{i}=next_state[{16 * i}+:16]!=want[{16 * i}+:16];")
    body.append(
        "assign assembly = ((want!=next_state) || aux) ^ (|{lane0,lane1,lane2,lane3,lane4,lane5,controller});"
    )
    return raw.replace("endmodule", "\n".join(body) + "\nendmodule")


def verify(text, root, workers=2):
    body = miter(text)
    put(root / "miter.v", body.encode())

    def run(claim):
        bad = claim in NEGATIVE
        strategy = "-falsify" if bad else "-verify"
        recipe = f"""read_liberty -ignore_miss_func {os.path.relpath(LIB, root)}
read_verilog -sv miter.v
prep -flatten -top {TOP}
check -assert
delete -output o:* w:{claim} %d
opt_clean -purge
sat {strategy} -prove {claim} 0 -show-inputs
"""
        put(root / (claim + ".ys"), recipe.encode())
        log = io.run(root, ["yosys", "-s", claim + ".ys"], claim + ".log", timeout=2100)
        proof = "model found: FAIL!" if bad else "no model found: SUCCESS!"
        need(
            log.count("SAT proof finished") == 1
            and ("SAT proof finished - " + proof) in log,
            "unexpected solver status",
        )
        print(claim, proof, flush=True)
        return (claim, "counterexample" if bad else "proved")

    with ThreadPoolExecutor(max_workers=workers) as pool:
        entries = dict(pool.map(run, PARTS + NEGATIVE))
    return {
        "gates": sha(text.encode()),
        "miter": sha(body.encode()),
        "inputs": 124,
        "claims": entries,
        "liberty": sha(LIB.read_bytes()),
        "physical": False,
        "approved": False,
    }


def mapping(folder):
    lib = os.path.relpath(LIB, folder)
    source = (folder / "src/project.v").read_bytes()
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
    put(folder / "map.ys", recipe.encode())
    log = io.run(folder, ["yosys", "-s", "map.ys"], "map.log")
    (area,) = re.findall(r"Chip area for module .*?:\s+([0-9.]+)", log)
    text = (folder / "mapped.v").read_text()
    report = verify(text, folder / "certificates")
    report.update(area_um2=area, source=sha(source))
    put(folder / "proof.json", dump(report))
    return report
