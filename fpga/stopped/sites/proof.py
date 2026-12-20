"""Prove one bank update on the original decoded sequential Verilog.

The monitor uses the first frame's state to predict the second. No
initial value, reset history or restriction on other lanes is supplied.
Yosys samples the two clock domains together. Nothing in frame 2's CLK
state is read by the property, only the newly stored BURST word.
"""

import argparse
import re
import subprocess
from pathlib import Path

from . import check, control
from .check import MODES, formatted, need, sha


def group(wires):
    return "{" + ",".join(reversed(wires)) + "}"


def harness(mode, files, mutant=False):
    labels, mapping, _, _, _ = control.inspect(mode, files)
    pins = control.validate_labels(labels)
    controls = {signal: k for k, signal in pins.items() if signal != "zero"}
    a = group([controls["a" + str(i)] for i in range(8)])
    op = group([controls["cmd" + str(i)] for i in range(6)])
    zeros = group(sorted(k for k, signal in pins.items() if signal == "zero"))
    outputs = group([s["q"] for s in mapping])
    source = files["post.v"].decode("ascii")
    header = "module sv_stopped (CLK, BURST, RX, LEDG_N, TX, BTN_N, LEDR_N);"
    need(
        source.count(header) == source.count("endmodule") == 1
        and "initial" not in source,
        "module",
    )
    source = source.replace(
        header,
        header[:-2] + ", bad, command, operand, current, wanted, active);\n"
        "output bad;\noutput [5:0] command;\noutput [7:0] operand;\n"
        "output [63:0] current;\noutput reg [63:0] wanted;\noutput reg active;",
    )
    count = 0
    whole = []
    for row in source.splitlines():
        if row.startswith("reg "):
            row, n = re.subn(r" = 0(?=,|;)", "", row)
            need("=" not in row, "unexpected initialization")
            count += n
        whole.append(row)
    need(count == 533, "remaining initial constraints")
    body = "\n".join(whole).split("endmodule")[0]
    if mutant:
        # Invert data at one storage input. The reference is unmodified.
        q = mapping[0]["q"]
        body, n = re.subn(
            r"( " + q + r" <= \w+ \? 1'b0 : )(n[0-9]+);",
            r"\g<1>!\g<2>;",
            body,
        )
        need(n == 1, "missing mutation")
    body += f"""
assign command={op};
assign operand={a};
assign current={outputs};
wire armed_case = {controls["armed"]} && ({zeros} == 6'b0) &&
                  (command == 0 || (command >= 16 && command <= 48));
always @(posedge BURST) begin
  active <= armed_case;
"""
    roles = (0, 1, 1, 0, 2, 3, 3, 2) if mode == "four" else (1, 0, 0, 1, 3, 2, 2, 3)
    for lane, role in enumerate(roles):
        field = f"[{lane * 8 + 7}:{lane * 8}]"
        word = f"current{field}"
        body += f"""
  wanted{field} <= command == 0 ? 8'd0 :
      (command == {22 + lane} || command == 31) ? operand :
      (command[5:4] == 2 && command[{role}]) ?
        (8'd21 * operand + 8'd25 * {word}) : {word};
"""
    return (
        body
        + """
end
assign bad = active && (wanted != current);
endmodule
"""
    ).encode("ascii")


def query(mutant):
    command = "read_verilog -sv proof.sv; hierarchy -top sv_stopped; proc; opt_clean; check -assert; "
    command += "sat -seq 2 -prove-skip 1 -prove bad 0 -show command,operand,current,wanted,active,bad "
    if mutant:
        return (
            command
            + "-falsify -set-at 1 command 31 -set-at 1 operand 1 -set-at 1 current 0"
        )
    return command + "-verify"


def prove(mode, files, folder):
    runs = {}
    for mutant, name in ((True, "inverted"), (False, "original")):
        path = folder / name
        path.mkdir(parents=True, exist_ok=False)
        source = harness(mode, files, mutant)
        (path / "proof.sv").write_bytes(source)
        script = query(mutant)
        print("Solving", mode, name, flush=True)
        log = path / "solve.log"
        with log.open("xb") as f:
            run = subprocess.run(
                ["yosys", "-Q", "-T", "-p", script],
                cwd=path,
                stdout=f,
                stderr=subprocess.STDOUT,
                timeout=7200,
                check=False,
            )
        output = log.read_text()
        status = "model found: FAIL!" if mutant else "no model found: SUCCESS!"
        need(
            run.returncode == 0
            and output.count("SAT proof finished - " + status) == 1
            and "No constraints for initial state found." in output,
            "proof failed\n" + output[-720:],
        )
        if mutant:
            witness = {
                (parts[0], parts[1]): parts[-1]
                for row in output.splitlines()
                if len(parts := row.split()) == 5 and parts[0] in {"1", "2"}
            }
            need(
                all(
                    witness.get((frame, "\\" + key)) == bits
                    for frame, key, bits in (
                        ("1", "operand", "00000001"),
                        ("1", "command", "011111"),
                        ("1", "current", "0" * 64),
                        ("2", "active", "1"),
                        ("2", "bad", "1"),
                        ("2", "wanted", "00000001" * 8),
                        ("2", "current", "00000001" * 7 + "00000000"),
                    )
                ),
                "unexpected mutation witness",
            )
        runs[name] = {
            "source": sha(source),
            "query": script,
            "outcome": "counterexample" if mutant else "proved",
        }
        print(name, status, flush=True)
    doc = {
        "mode": mode,
        "configuration": check.PARTS[mode],
        "netlist": check.DECODED[mode],
        "proofs": runs,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }
    (folder / "proof.json").write_bytes(formatted(doc))
    return doc


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=MODES)
    p.add_argument("folder", type=Path)
    p.add_argument("--input", type=Path)
    args = p.parse_args()
    if args.input:
        folder = args.input
        raw = {
            k: (folder / k).read_bytes()
            for k in (
                "arm.bin",
                "serial.bin",
                "held.bin",
                "run.json",
                "post.v",
                "observe.log",
            )
        }
    else:
        from .archive import read

        raw = read(args.mode)
    result = prove(args.mode, raw, args.folder)
    print(args.mode, sha(formatted(result)), "one conditional update, HOLD")


if __name__ == "__main__":
    main()
