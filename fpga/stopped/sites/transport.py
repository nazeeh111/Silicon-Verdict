"""Run a simulation-only shared-logic intervention through the normal UART.

Use a fresh process per scenario. The serial interface drives every state
load. Only the fault selector is added to the configuration. A received
capture is retained even when a guard rejects it. Never program this model.
"""

import argparse
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from .. import protocol
from . import archive, check, program, sequential
from .check import HERE, MODES, formatted, need, sha

BEFORE = "4a0c51bb2a7f8693d11a92c5eab0e5cf19c0dc92"
FROZEN = "137e616eb31c1cb969d38f294dbae18a232f658a88634760ed75c51960fb2f69"
PLAN = "6c6eb60d762abdace0982db92a3c4315997646c1e53fc0fadd315e34e2e77dac"
OPERANDS = (6, 19, 30, 47)
TRIALS = [[a, 0, 1, 15] for a in OPERANDS]
PACKETS = 32


def freeze(mode):
    raw = (HERE / "wire-targets.json").read_bytes()
    need(
        sha(raw) == FROZEN and sha((HERE / "wire-plan.md").read_bytes()) == PLAN,
        "changed predictions",
    )
    doc = json.loads(raw)
    pred = doc["predictions"][mode]
    need(
        doc["inputs"] == list(OPERANDS)
        and pred["source"] == check.DECODED[mode]
        and doc["q"] == 0,
        "untested input",
    )
    return pred


def insert(source, targets):
    select = {t["q"]: i for i, t in enumerate(targets, 1)}
    need(len(select) == 42, "scenario list")
    lines = []
    for line in source.decode("ascii").splitlines():
        if line.startswith("module sv_stopped "):
            lines.extend([line[:-2] + ", fault_select);", "input [5:0] fault_select;"])
            continue
        if line.startswith("assign "):
            left, right = line.split(" = ", 1)
            key = left.split()[1]
            if key in select:
                pos = select.pop(key)
                need(right.endswith(";") and "*/" in right, "wrong connection")
                line = (
                    left
                    + " = ("
                    + right[:-1]
                    + ") ^ (fault_select == 6'd"
                    + str(pos)
                    + ");"
                )
        lines.append(line)
    need(not select, "missing intervention")
    return ("\n".join(lines) + "\n").encode("ascii")


def fixture():
    base = (HERE.parent / "pins_tb.sv").read_bytes()
    need(
        sha(base) == "7acb7ff9b44e47bdae1fc2456af11e09068952a37fae0041b5085f60b064dd79",
        "unknown UART model",
    )
    edits = {
        "sv_stopped dut(.CLK(clk),": """integer setting;
    reg [5:0] select_line=0;
    sv_stopped dut(.fault_select(select_line),.CLK(clk),""",
        "if(received!==wanted || red_n": "if((received!==wanted && (armed || message[39:32]!=8'h2f)) || red_n",
        'file=$fopen(path,"r");': """if(!$value$plusargs("scenario=%d",setting) || setting<0 || setting>42)
            $fatal(1,"invalid scenario");
        file=$fopen(path,"r");""",
        "#25783;": "if(request[39:32]==8'h2f) select_line=setting[5:0];\n                #25783;",
        "                repeat(24) @(negedge clk);": "                select_line=0;\n                repeat(24) @(negedge clk);",
        "if(total!=9)": "if(total!=16)",
        "repeat(950000)": "repeat(2100000)",
    }
    text = base.decode("ascii")
    for old, new in edits.items():
        need(text.count(old) == 1, "fixture changed")
        text = text.replace(old, new)
    return text.encode("ascii")


def inputs(mode):
    post = archive.read(mode)["post.v"]
    targets = sequential.scan(
        post.decode("ascii"),
        json.loads((archive.STORE / mode / "sites.json").read_bytes()),
    )
    need(
        freeze(mode)["interventions"] == sha(formatted(targets)), "different fault set"
    )
    wire = check.history(mode, TRIALS)[2]
    stream = program.sequence(mode, program.encode(mode, TRIALS))
    need(
        wire == b"".join(t + a + s + r for _, t, a, s, r, _ in stream),
        "request disagreement",
    )
    vectors = []
    for j in range(16):
        packet = wire[74 * j : 74 * j + 74]
        period = (109313, 177137, 51383, 238841, 139927)[j % 5]
        vectors.append(
            f"{packet[:8].hex()} {packet[8:37].hex()} {packet[37:45].hex()} {packet[45:].hex()} 1 {period}\n"
        )
    return {
        "case.sv": insert(post, targets),
        "pins_tb.sv": fixture(),
        "pins.txt": "".join(vectors).encode("ascii"),
        "sites.json": formatted(targets),
    }


def read(text):
    lines = text.splitlines()
    need(
        len(lines) >= 35
        and lines[32:34]
        == ["CAUGHT 17 reset edges", "PASS 16 bursts, 32 frames, idle fault and reset"]
        and re.fullmatch(r"- pins_tb.sv:\d+: Verilog \$finish", lines[34]),
        "incomplete or failed control",
    )
    data = bytearray()
    for row in lines[:32]:
        m = re.fullmatch("FRAME ([0-9a-f]{16}) ([0-9a-f]{58})", row)
        need(m is not None, "unreadable response")
        data.extend(bytes.fromhex(m[1] + m[2]))
    return bytes(data)


def inspect(mode, scenario, blob):
    need(len(blob) == 37 * PACKETS and 0 <= scenario <= 42, "serial length or scenario")
    predicted = freeze(mode)["results"][scenario]
    nominal = check.history(mode, TRIALS)[2]
    state = None
    captured = []
    for index in range(PACKETS):
        f = blob[index * 37 : (index + 1) * 37]
        wanted = nominal[index * 37 : (index + 1) * 37]
        need(
            f[:8] == wanted[:8] and check.crc(f[8:-1]) == f[8:], "frame request or CRC"
        )
        step = protocol.Step(mode, f[2], f[3], f[4], f[5])
        state, values = step.inspect(f[0], f[8:], state)
        need(f[:20] == wanted[:20], "unexpected protocol status")
        if index % 8 != 7 or scenario == 0:
            need(f == wanted, "wrong unperturbed response")
        if index % 8 == 7:
            ref = wanted[20:36]
            selected = values[6:14] + bytes([values[0], values[5]])
            mismatch = [k for k in range(16) if values[k] != ref[k]]
            captured.append(
                {
                    "a": f[4],
                    "word": values.hex(),
                    "matches": selected.hex() == predicted[index // 8],
                    "changes": mismatch,
                    "counter_reject": 15 in mismatch,
                    "unanimous_wrong": len(set(values[6:14])) == 1
                    and values[6] != ref[6],
                    "control_reject": any(i < 6 or i > 13 for i in mismatch),
                }
            )
    need([r["a"] for r in captured] == list(OPERANDS), "changed operand order")
    return captured


def run(mode, folder):
    files = inputs(mode)
    folder.mkdir(parents=True, exist_ok=False)
    for key, b in files.items():
        (folder / key).write_bytes(b)
    rejected = []
    with tempfile.TemporaryDirectory(
        prefix="wire-", ignore_cleanup_errors=True
    ) as objects:
        need(all(not c.isspace() for c in objects), "space in object directory")
        env = {**os.environ, "TMPDIR": objects}
        with (folder / "build.log").open("xb") as log:
            subprocess.run(
                [
                    "verilator",
                    "--binary",
                    "--timing",
                    "--sched-zero-delay",
                    "-j",
                    "1",
                    "--top-module",
                    "tb_pins",
                    "--Mdir",
                    objects,
                    "--output-split",
                    "8000",
                    "--output-split-cfuncs",
                    "400",
                    "-CFLAGS",
                    "-O1",
                    "-Wno-fatal",
                    "-Wno-TIMESCALEMOD",
                    "case.sv",
                    "pins_tb.sv",
                ],
                cwd=folder,
                check=True,
                timeout=10800,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        print("Compiled", mode, flush=True)
        for j in range(43):
            path = folder / f"trial-{j}.log"
            try:
                with path.open("xb") as log:
                    subprocess.run(
                        [
                            str(Path(objects) / "Vtb_pins"),
                            "+vectors=pins.txt",
                            f"+scenario={j}",
                        ],
                        cwd=folder,
                        env=env,
                        check=True,
                        timeout=3600,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                    )
                data = read(path.read_text())
                rows = inspect(mode, j, data)
                print(mode, j, sha(data), [r["changes"] for r in rows], flush=True)
                if not all(r["matches"] for r in rows):
                    rejected.append(j)
            except (ValueError, subprocess.SubprocessError) as exc:
                print("Failed", j, str(exc)[-200:], flush=True)
                rejected.append(j)
                if not j:
                    break
    need(not rejected, "rejected cases " + str(rejected))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=MODES)
    cli.add_argument("folder", type=Path)
    args = cli.parse_args()
    run(args.mode, args.folder)
    print(args.mode, "43 serial trials complete. Digital only. HOLD")


if __name__ == "__main__":
    main()
