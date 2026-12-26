"""Paired one-step SAT check on the actual instrumented Verilog, without a gate evaluator."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from ......check import formatted, need, sha
from ... import synthesis
from . import images as im

LINE = re.compile(
    r"^/\* FF .*?\*/ always @\(posedge (CLK|BURST)\) if \(([^()]+)\) (n\d+|TX) <= (.+);$"
)

SCRIPT = """read_verilog -sv proof.sv
prep -top joint -flatten
check -assert
sat -set-def-inputs -set valid 1 -set safe 1 -prove leak 0 -verify -show-inputs
sat -set-def-inputs -set valid 1 -set safe 1 -set off 1 -prove leak 0 -verify -show-inputs
sat -set-def-inputs -set valid 1 -set safe 0 -set off 1 -prove leak 0 -falsify -show-inputs
"""


def cut(source, order):
    """Retain each switched equation verbatim. Replace only the FF assignments."""
    index = {k: i for i, k in enumerate(order)}
    rows = [
        """`default_nettype none
module step(state,CLK,BURST,RX,BTN_N,fault_select,second_select,next_q,pins);
 input [532:0] state;
 input CLK,BURST,RX,BTN_N;
 input [5:0] fault_select,second_select;
 output [532:0] next_q;
 output [2:0] pins;
 """
    ]
    seen = {}
    for line in source.decode("ascii").splitlines():
        if not line or line.startswith(
            ("//", "module ", "endmodule", "input ", "output ")
        ):
            continue
        if line.startswith("reg "):
            items = re.findall(r"n\d+|TX", line)
            need(
                items
                and all(k in index for k in items)
                and line.count(" = 0") == len(items),
                "initial state",
            )
            rows.extend(f"wire {k} = state[{index[k]}];" for k in items)
        elif "always" in line:
            m = LINE.fullmatch(line)
            need(m is not None and m[3] not in seen, "unknown sequential logic")
            seen[m[3]] = m[1]
            rows.append(f"assign next_q[{index[m[3]]}] = {m[2]} ? ({m[4]}) : {m[3]};")
        else:
            need(line.startswith(("wire ", "assign ", "/* FF ")), "nonlocal statement")
            rows.append(line)
    need(
        set(seen) == set(order) and list(seen.values()).count("CLK") == 389,
        "unbound flip-flops",
    )
    return "\n".join([*rows, "assign pins = {TX,LEDG_N,LEDR_N};", "endmodule", ""])


def concat(seq):
    return "{" + ", ".join(seq) + "}"


def miter(name, tr, taps, pairs):
    raw = im.fixture(name, tr, taps)["case.sv"]
    guard, temps = im.separated(name, tr)
    # Leave all 533 stored bits symbolic. Only the eight temporary receiver
    # inputs may differ between the copies.
    order = tuple(sorted(set(tr.net.regs) - set(temps))) + temps
    need(len(order) == 533 and len(pairs) > 0, "miter dimension")

    def word(keys):
        return concat(f"left[{order.index(k)}]" for k in keys)

    fixed = im.controls(tr)
    setting = "".join(str(v) for v in fixed.values())
    cases = " || ".join(f"(first==6'd{a} && second==6'd{b})" for a, b in pairs)
    joint = f"""
module joint(input wire [532:0] left, input wire [7:0] other,
 input wire CLK,BURST,RX,BTN_N, input wire [5:0] first, second,
 output wire valid, safe, off, leak);
 wire [532:0] a,b;
 wire [2:0] p,q;
 step nominal(left,CLK,BURST,RX,BTN_N,6'd0,6'd0,a,p);
 step changed({{other,left[524:0]}},CLK,BURST,RX,BTN_N,first,second,b,q);
 assign off = first==0 && second==0;
 assign valid = ({word(fixed)} == 13'b{setting}) && (off || {cases});
 assign safe = {word(guard)} != 3'b110;
 assign leak = (p!=q) || (a[524:0]!=b[524:0]) || (off && a[532:525]!=b[532:525]);
endmodule
"""
    return (cut(raw, order) + joint).encode("ascii")


def assess(log):
    answers = re.findall(
        rb"^SAT proof finished - .+?: (SUCCESS|FAIL)!", log, re.MULTILINE
    )
    need(
        answers == [b"SUCCESS", b"SUCCESS", b"FAIL"],
        "isolation, flush or guard counterexample",
    )
    return [
        "equivalent outside temporary state",
        "full agreement after flush",
        "counterexample without guard",
    ]


def run(name, root):
    tr, taps, pairs = im.envelope(name)
    buf = miter(name, tr, taps, pairs)
    root.mkdir(parents=True, exist_ok=False)
    synthesis.put(root, "proof.sv", buf)
    synthesis.put(root, "check.ys", SCRIPT.encode("ascii"))
    with (root / "proof.log").open("xb") as f:
        p = subprocess.run(
            ["yosys", "-Q", "-T", "-s", "check.ys"],
            cwd=root,
            stdout=f,
            stderr=subprocess.STDOUT,
            timeout=1800,
            check=False,
        )
    log = (root / "proof.log").read_bytes()
    if p.returncode:
        print(log[-2600:].decode(errors="replace"), flush=True)
        raise ValueError(f"formal comparison failed in {name}")
    report = {
        **im.manifest(),
        "name": name,
        "pairs": [list(r) for r in pairs],
        "design": sha(buf),
        "script": sha(SCRIPT.encode("ascii")),
        "checks": assess(log),
        "yosys": subprocess.check_output(["yosys", "-V"], text=True).strip(),
    }
    synthesis.put(root, "formal.json", formatted(report))
    print(
        "CheckedMiter",
        json.dumps(report, separators=(",", ":"), sort_keys=True),
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("name", choices=im.NAMES)
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    run(args.name, args.folder)
