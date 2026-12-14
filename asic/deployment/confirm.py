"""Check settled endpoint predicates with a second, two-step Yosys model.

Extract each input and output pin from the delivered text independently of
the packed simulation. The proof has no analog delay model, no timing trial
and no claim about glitches.
"""

import re
import subprocess
from itertools import pairwise

from asic.accumulator.proof import LIB, state_map
from manufacturing.prove import DFF
from manufacturing.records import digest, require

from .stage import TOP


def model(net, rows):
    text = net.decode()
    pins = {}
    cells = {}
    original = state_map(text)
    for name, body in re.findall(r"(?m)^ sg13cmos5l_\w+\s+(\w+)\s*\(([^;]*)\);", text):
        for pin, value in re.findall(r"\.(\w+)\(([^()]*)\)", body):
            key = name + "/" + pin
            require(key not in pins, "alias")
            pins[key] = value.strip()
            cells.setdefault(name, []).append(key)
    wires = {}

    def index(pin):
        val = pins[pin]
        require(val and not any(x.isspace() for x in val), "bad pin")
        return wires.setdefault(val, len(wires))

    expressions = []
    groups = {"direction": 0, "settled_sides": 0}
    supported = dict.fromkeys(groups, 0)
    control = None
    for index_row, row in enumerate(rows):
        chain = row["path"]["path"]
        predicates = []
        for _, b, u, v in chain:
            idx = index(u)
            require(idx == index(v) and b in (0, 1), "wire mismatch")
            predicates.append(
                f"(before_q[{idx}]==1'b{b} && after_q[{idx}]==1'b{b ^ 1})"
            )
        route = "(" + " && ".join(predicates) + ")"
        # Walk the observed path in circuit order. A JSON map of side pins
        # need not preserve their original order or include them all.
        other = {}
        for a, b in pairwise(chain):
            src, out = a[-1], b[-2]
            name = src.split("/")[0]
            require(
                out.split("/")[0] == name and out.endswith(("/X", "/Y")),
                "gate continuity",
            )
            for key in cells[name]:
                if key not in (src, out):
                    other[key] = pins[key].lstrip(chr(92))
        require(other == row["path"]["side"], "side pin inventory")
        quiet = [f"(before_q[{index(pin)}]==after_q[{index(pin)}])" for pin in other]
        for tag, condition in (
            ("direction", route),
            ("settled_sides", "(" + " && ".join([route, *quiet]) + ")"),
        ):
            count = row[tag]["count"]
            first = row[tag]["first"]
            require(
                type(count) is int
                and 0 <= count <= 65536
                and (
                    (first is None and count == 0)
                    or (type(first) is int and 0 <= first < 65536 and count > 0)
                ),
                "witness range",
            )
            if first is None:
                expressions.append(condition)
                groups[tag] += 1
            else:
                # The predicate must hold at the first witness and nowhere earlier.
                expressions.append(
                    f"((word<=16'd{first}) && ((word==16'd{first}) != {condition}))"
                )
                supported[tag] += 1
                if tag == "settled_sides" and control is None:
                    control = (index_row, first, f"(word==16'd{first}) && {condition}")
    n = len(wires)
    require(n > 0 and len(expressions) == 2 * len(rows), "empty test")

    def cut(match):
        i, args = original[match[1]]
        return (
            f"assign {args['Q']} = initial_q[{i}]; assign next_q[{i}] = {args['D']} ;"
        )

    core, k = DFF.subn(cut, text)
    require(
        k == 124
        and core.count("endmodule") == 1
        and core.count(f"module {TOP} (") == 1,
        "module header",
    )
    core = core.replace(
        f"module {TOP} (", "module observe (initial_q, next_q, signals, "
    )
    core = core.replace(
        " input clk;",
        f" input [123:0] initial_q; output [123:0] next_q; output [{n - 1}:0] signals;\n input clk;",
    )
    core = core.replace(
        "endmodule",
        "\n".join(f" assign signals[{k}] = {name} ;" for name, k in wires.items())
        + "\nendmodule",
    )
    require(control is not None, "no positive control")
    monitor = (
        f"""
module compare(input [7:0] a,b, output mismatch, canary);
  wire [15:0] word={{b,a}};
  wire [123:0] load={{4'd0,{{15{{b}}}}}};
  wire [123:0] nextval;
  wire [{n - 1}:0] before_q,after_q;
  observe left(.initial_q(load),.next_q(nextval),.signals(before_q),
    .clk(1'b0),.rst_n(1'b1),.ena(1'b1),.ui_in(a),.uio_in(8'h2f));
  observe right(.initial_q(nextval),.signals(after_q),
    .clk(1'b0),.rst_n(1'b1),.ena(1'b1),.ui_in(a),.uio_in(8'h2f));
  assign canary = {control[2]};
  wire [{len(expressions) - 1}:0] failures;
  assign mismatch = |failures;
"""
        + "\n".join(
            f"  assign failures[{k}] = {condition};"
            for k, condition in enumerate(expressions)
        )
        + "\nendmodule\n"
    )
    return core + monitor, {
        "tested": len(rows),
        "all_false": groups,
        "first_witness": supported,
        "watched": n,
        "deliberate_denial": {
            "row": control[0],
            "a": control[1] % 256,
            "b": control[1] // 256,
        },
    }


def run(net, rows, dest):
    src, count = model(net, rows)
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "query.v").write_text(src)
    (dest / "model.lib").write_bytes(LIB.read_bytes())
    script = """read_liberty -ignore_miss_func model.lib
read_verilog -sv query.v
prep -flatten -top compare
check -assert
sat -verify -prove mismatch 0 -show a,b
sat -falsify -prove canary 0 -show a,b
"""
    (dest / "query.ys").write_text(script)
    with (dest / "query.log").open("xb") as f:
        tool = subprocess.run(
            ["yosys", "-s", "query.ys"],
            cwd=dest,
            stdout=f,
            stderr=subprocess.STDOUT,
            check=False,
            timeout=900,
        )
    lines = (dest / "query.log").read_text()
    result = [s.strip() for s in lines.splitlines() if "SAT proof finished" in s]
    require(
        tool.returncode == 0
        and result
        == [
            "SAT proof finished - no model found: SUCCESS!",
            "SAT proof finished - model found: FAIL!",
        ],
        "settled path predicate disagreement\n" + lines[-900:],
    )
    for pin in ("a", "b"):
        (answer,) = re.findall(
            r"(?m)^ +\\" + pin + r" +(\d+) +[a-f0-9]+ +[01]+ *$", lines
        )
        require(int(answer) == count["deliberate_denial"][pin], "control vector")
    return {
        **count,
        "netlist": digest(net),
        "model": digest(src.encode()),
        "library": digest(LIB.read_bytes()),
        "proof": result,
        "physical": False,
    }
