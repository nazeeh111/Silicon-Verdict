"""Prove one ideal rising-edge transition of the exact routed shuttle netlist.

Use an independently specified 392-bit state and combinational byte oracle.
Every symbolic current state is admitted, including unreachable assignments.
Keep propagated clock and asynchronous clear cones in the SAT problem.
"""

import hashlib
import json
import re
import subprocess
import os

from library import ROOT, HERE, CMOS, verify
from shuttle import TOP, SHUTTLE, validate

OUT = ROOT / "build/sg13/state"
FF = re.compile(r"\bsg13cmos5l_dfrbpq_1\s+(\w+)\s*\(([^;]+)\);")


def transition(v):
    words = ["a0", "b0", "a1", "b1", "edges"]
    for i in range(15):
        words += [f"lane_{i}.sampled", f"lane_{i}.a_q"]
        if i:
            words += [f"lane_{i}.b_q"]
    if len(set(words)) != 49:
        raise ValueError("state width")
    expected = {
        name + f"[{bit}]": 8 * n + bit
        for n, name in enumerate(words)
        for bit in range(8)
    }

    def cut(m):
        pins = dict(re.findall(r"\.(\w+)\(([^()]*)\)", m[2]))
        i = expected.pop(pins["Q"].strip().lstrip("\\"))
        return (
            f"assign {pins['Q']} = present[{i}];\n"
            f" assign actual[{i}] = {pins['D']} ;\n"
            f" assign clocks[{i}] = {pins['CLK']} ;\n"
            f" assign clears[{i}] = {pins['RESET_B']} ;"
        )

    v, n = FF.subn(cut, v)
    if (
        n != 392
        or expected
        or v.count("endmodule") != 1
        or v.count("module " + TOP + " (") != 1
    ):
        raise ValueError("could not cut complete state")
    start = "module " + TOP + " ("
    v = v.replace(start, start + "present,mismatch,bad_d,bad_clock,bad_clear,")
    v = v.replace(
        " input clk;",
        """ input clk;
 input [391:0] present;
 output mismatch, bad_d, bad_clock, bad_clear;
 wire [391:0] actual, clocks, clears, correct;
 wire [2:0] command = uio_in[7:5];
 wire [3:0] index = uio_in[3:0];""",
    )
    declarations = []
    answers = {}
    for j, k in enumerate(words):
        ident = k.replace(".", "_")
        declarations.append(f"wire [7:0] {ident} = present[{j * 8}+:8];")
    for i, old in enumerate(words[:4], 1):
        answers[old] = f"!rst_n ? 0 : ena && command=={i} ? ui_in : {old}"
    answers["edges"] = "!rst_n ? 0 : edges + ena"
    reads = ["edges"]
    for n in range(15):
        prefix = f"lane_{n}."
        a, b = prefix.replace(".", "_") + "a_q", prefix.replace(".", "_") + "b_q"
        grp = f"lane_{n}_sampled"
        func = (
            a
            if n == 0
            else f"{a}^{b}"
            if n in (1, 14)
            else f"{a}+{b}"
            if n <= 7
            else f"8'd3*{a}+8'd5*{b}"
        )
        answers[prefix + "sampled"] = func
        reads.insert(0, f"index=={n} ? {grp} : ")
        allow = f"ena && (uio_in[4] || index=={n})"
        for letter in ("a", "b") if n else ("a",):
            key = prefix + letter + "_q"
            old = key.replace(".", "_")
            answers[key] = (
                f"!rst_n ? 0 : ({allow} && command==5) ? {letter}0 : ({allow} && command==6) ? {letter}1 : {old}"
            )
    for i, word in enumerate(words):
        declarations.append(f"assign correct[{i * 8}+:8]={answers[word]};")
    declarations.append("wire [7:0] normal=" + "".join(reads) + ";")
    declarations.append("""wire [7:0] diag = index==0 ? a0 : index==1 ? b0 :
  index==2 ? a1 : index==3 ? b1 : index==4 ? 8'h53 : index==5 ? 8'h56 : 0;
wire [7:0] reply = ena ? ((command==7) ? diag : normal) : 0;
wire data_mismatch = (actual != correct) || (uo_out != reply) || (uio_oe != 0) || (uio_out != 0);
wire clock_mismatch = (clocks != {392{clk}});
wire clear_mismatch = !(&clears);
assign mismatch = data_mismatch || clock_mismatch || clear_mismatch;
// Negative controls perturb a captured bit, a delivered clock and a reset tie.
assign bad_d = ((actual ^ (392'd1 << 40)) != correct);
assign bad_clock = ((clocks ^ 392'd1) != {392{clk}});
assign bad_clear = !(&(clears ^ 392'd1));""")
    return v.replace("endmodule", "\n".join(declarations) + "\nendmodule")


def main():
    verify()
    validate()
    net = (SHUTTLE / "submission" / (TOP + ".v")).read_text()
    OUT.mkdir(exist_ok=True, parents=True)
    word = transition(net)
    (OUT / "cut.v").write_text(word)
    lib = CMOS / "lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"
    steps = [
        "read_liberty -ignore_miss_func " + os.path.relpath(lib, OUT),
        "read_verilog -sv cut.v",
        "prep -flatten -top " + TOP,
        "check -assert",
        "sat -verify -prove mismatch 0 -show-inputs",
        *(
            f"sat -falsify -prove {mutant} 0"
            for mutant in ("bad_d", "bad_clock", "bad_clear")
        ),
    ]
    (OUT / "proof.ys").write_text("\n".join(steps) + "\n")
    with (OUT / "proof.log").open("wb") as s:
        subprocess.run(
            ["yosys", "-s", "proof.ys"],
            cwd=OUT,
            check=True,
            stdout=s,
            stderr=subprocess.STDOUT,
            timeout=7200,
        )
    log = (OUT / "proof.log").read_text()
    if (
        log.count("SAT proof finished - no model found: SUCCESS!") != 1
        or log.count("SAT proof finished - model found: FAIL!") != 3
    ):
        raise ValueError("missing solver receipt")
    sha = lambda x: hashlib.sha256(x).hexdigest()
    report = dict(
        domain="routed_shuttle_boolean_transition",
        hardware=False,
        registers=392,
        state_variables=392,
        primary_inputs=19,
        observed_outputs=24,
        test="all assignments of present state and primary inputs",
        proof="equivalent",
        faults_detected=["capture_data_flip", "inverted_clock", "asserted_clear"],
        netlist=sha(net.encode()),
        liberty=sha(lib.read_bytes()),
        harness=sha(word.encode()),
        script=sha((OUT / "proof.ys").read_bytes()),
        implementation=sha((HERE / "state_proof.py").read_bytes()),
    )
    (OUT / "receipt.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report)


if __name__ == "__main__":
    main()
