"""Check the arithmetic transition with independent starting bytes and a fault control.

The two symbolic time samples compare only the active BURST update. The
assumptions describe the command boundary, not reachability, metastability
or cross-domain timing. No initial state or equality of lanes is assumed.
"""

import argparse
import re
from pathlib import Path

from .... import check, proof
from ....check import formatted, need, sha
from . import model
from .synthesis import checked, put


def harness(mode, root, inverted, *, origin="macos"):
    source, _, mapping, labels = model.state(mode, root, origin=origin)
    text = source.decode("ascii")
    match = re.search(r"^module sv_stopped \(([^;]+)\);$", text, re.MULTILINE)
    need(
        match and text.count("endmodule") == 1 and "initial" not in text,
        "source envelope",
    )
    header = match[0][:-2] + ", active, command, operand, current, wanted, bad);"
    regs = [
        "output reg active;",
        "output [5:0] command;",
        "output [7:0] operand;",
        "output [63:0] current;",
        "output reg [63:0] wanted;",
        "output bad;",
    ]
    text = text.replace(match[0], "\n".join([header, *regs]))
    # Initializers emitted by the decoder must not constrain a symbolic lane.
    n = 0
    parts = []
    for row in text.splitlines():
        if row.startswith("reg "):
            row, k = re.subn(r" = 0(?=,|;)", "", row)
            need("=" not in row, "initializer")
            n += k
        parts.append(row)
    need(n == 533 and parts.count("endmodule") == 1, "unrestricted state")
    code = "\n".join(parts[: parts.index("endmodule")]) + "\n"
    if inverted:
        key = mapping[0]["q"]
        code, n = re.subn(
            r"( " + key + r" <= n\d+ \? 1'b0 : )(n\d+);", r"\g<1>!\g<2>;", code
        )
        need(n == 1, "missing inverted D bit")

    names = {signal: key for key, signal in labels.items() if signal != "zero"}
    zeros = proof.group(
        sorted(key for key, signal in labels.items() if signal == "zero")
    )
    a = proof.group([names["a" + str(j)] for j in range(8)])
    cmd = proof.group([names["cmd" + str(j)] for j in range(6)])
    data = proof.group([v["q"] for v in mapping])
    code += f"""
assign command = {cmd};
assign operand = {a};
assign current = {data};
assign bad = active && (current != wanted);
always @(posedge BURST) begin
  active <= {names["armed"]} && ({zeros} == 6'b0)
         && (command == 0 || (command >= 16 && command <= 48));
"""
    for j, role in enumerate((0, 1, 1, 0, 2, 3, 3, 2)):
        r = role ^ (mode == "exchange4")
        field = f"[{j * 8 + 7}:{j * 8}]"
        q = "current" + field
        code += f"""
  wanted{field} <= (command == 0) ? 8'b0 :
      (command == {22 + j} || command == 31) ? operand :
      (command[5:4] == 2 && command[{r}]) ?
        (operand + (operand << 2) + (operand << 4) +
         {q} + ({q} << 3) + ({q} << 4)) : {q};
"""
    return (code + "end\nendmodule\n").encode("ascii")


def verify_result(output, mutant):
    status = "model found: FAIL!" if mutant else "no model found: SUCCESS!"
    need(
        output.count("SAT proof finished - " + status) == 1
        and "No constraints for initial state found." in output,
        "SAT outcome",
    )
    if mutant:
        fields = {
            (bits[0], bits[1]): bits[-1]
            for line in output.splitlines()
            if len(bits := line.split()) == 5 and bits[0] in ("1", "2")
        }
        for frame, name, expected in [
            ("1", "operand", "00000001"),
            ("1", "command", "011111"),
            ("1", "current", "0" * 64),
            ("2", "active", "1"),
            ("2", "bad", "1"),
            ("2", "wanted", "00000001" * 8),
            ("2", "current", "00000001" * 7 + "00000000"),
        ]:
            need(
                fields.get((frame, "\\" + name)) == expected,
                "mutated-bit counterexample",
            )


def exercise(mode, pins, out, *, origin="macos"):
    image, logic = model.identity(mode, origin)
    results = {}
    for label, invert in (("inverted", True), ("unaltered", False)):
        folder = out / label
        folder.mkdir(parents=True, exist_ok=False)
        (folder / "home").mkdir()
        source = harness(mode, pins, invert, origin=origin)
        put(folder, "proof.sv", source)
        script = proof.query(invert)
        output = checked(folder, "solve", ["yosys", "-Q", "-T", "-p", script])
        verify_result(output, invert)
        results[label] = {
            "source": sha(source),
            "query": script,
            "outcome": "counterexample" if invert else "proved",
            "log": sha(output.encode()),
        }
        print(mode, label, results[label]["outcome"], flush=True)
    record = {
        "mode": mode,
        "logic": logic,
        "image": image,
        "proofs": results,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }
    put(out, "formal.json", formatted(record))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=check.MODES)
    ap.add_argument("pins", type=Path)
    ap.add_argument("output", type=Path)
    opt = ap.parse_args()
    exercise(opt.mode, opt.pins, opt.output)
