"""Second implementation of the shared-logic experiment using sequential Verilog.

Recover the cones by scanning the source independently of network.py. Keep
the decoded equations and flop actions. Add one preload mux to the target
registers and controlled XORs at the selected primitive outputs. No FPGA
image is modified, and these files must not be built into an FPGA image.
"""

import argparse
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from . import check, control
from .check import HERE, MODES, formatted, need, sha


def scan(source, mapping):
    """Follow the operands of every D expression, collapsing pass-through FF aliases."""
    fanin = {}
    outputs = {}
    roots = {}
    for line in source.splitlines():
        if "always @(posedge BURST)" in line:
            name = line.split("<=")[0].split()[-1]
            term = line.split(" : ")[1][:-1]
            need(name not in roots and term.startswith("n"), "ambiguous FF")
            roots[name] = term
        if "assign " not in line:
            continue
        lhs, right = line.split("assign ")[1].split("=")
        key = lhs.strip()
        need(key not in fanin, "duplicate definition")
        fanin[key] = set(re.findall(r"\bn[0-9]+\b", right))
        if "/*" in right:
            tag = right.split("*/")[0].split()
            need(tag[1] in ("LUT", "CARRY"), "primitive")
            outputs[key] = (tag[1], *map(int, tag[2:]))
    need(
        len(roots) == 144 and len(set(outputs.values())) == len(outputs),
        "coordinate count",
    )
    owners = {k: set() for k in outputs}
    for row in mapping:
        seen = set()
        pending = [roots[row["q"]]]
        while pending:
            net = pending.pop()
            if net in seen:
                continue
            seen.add(net)
            if net in outputs:
                owners[net].add(row["address"])
            pending.extend(fanin.get(net, []))
    shared = sorted(
        (k for k in owners if len(owners[k]) >= 2), key=lambda k: outputs[k]
    )
    solo = roots[mapping[0]["q"]]
    need(len(shared) == 41 and len(owners[solo]) == 1, "intervention targets")
    return [
        {"q": k, "location": list(outputs[k]), "addresses": sorted(owners[k])}
        for k in [*shared, solo]
    ]


def bundle(mode):
    # Use only the verified traces for arithmetic labels. Echo labels
    # are the independently testable, conditional controls in the audit.
    root = HERE / "records" / mode
    mapping, raw = check.record(mode, root)
    text = raw["post.v"].decode("ascii")
    clk = json.loads((root / "control/inputs.json").read_bytes())
    labels = control.validate_labels(clk)
    echoes = json.loads((HERE / "results" / (mode + ".json")).read_bytes())["echoes"]
    sites = scan(text, mapping)
    select = {e["q"]: index for index, e in enumerate(sites, 1)}
    loads = {e["q"]: f"prior[{e['bit']}]" for e in mapping + echoes}
    for k, v in labels.items():
        if re.fullmatch(r"a[0-7]", v):
            loads[k] = "operand[" + v[-1] + "]"
        elif v.startswith("cmd"):
            loads[k] = "1'b" + str(47 >> int(v[-1]) & 1)
        else:
            need(v in ("armed", "token", "zero"), "controller label")
            loads[k] = "1'b1" if v == "armed" else "1'b0"
    need(len(loads) == 102 and len(select) == 42, "state and interventions")
    instrument = []
    for line in text.splitlines():
        if line.startswith("module sv_stopped "):
            instrument.append(
                line[:-2]
                + ", preset, operand, prior, site, data_word, direct_byte, inverse_byte);"
            )
            instrument.extend(
                [
                    "input preset;",
                    "input [7:0] operand, prior;",
                    "input [5:0] site;",
                    "output [63:0] data_word;",
                    "output [7:0] direct_byte, inverse_byte;",
                ]
            )
            continue
        if "always @(posedge" in line:
            prefix, statement = line.split(" if (")
            q = statement.split("<=")[0].split()[-1]
            if q in loads:
                line = (
                    prefix
                    + " if (preset) "
                    + q
                    + " <= "
                    + loads.pop(q)
                    + "; else if ("
                    + statement
                )
        if line.startswith("assign "):
            lhs, rhs = line.split(" = ", 1)
            key = lhs.split()[1]
            if key in select:
                need(rhs.endswith(";") and "*/" in rhs, "unidentified output")
                line = (
                    lhs
                    + " = ("
                    + rhs[:-1]
                    + ") ^ (site == 6'd"
                    + str(select.pop(key))
                    + ");"
                )
        if line == "endmodule":
            for port, rows in (
                ("data_word", mapping),
                ("direct_byte", echoes[:8]),
                ("inverse_byte", echoes[8:]),
            ):
                instrument.append(
                    "assign "
                    + port
                    + " = {"
                    + ",".join(r["q"] for r in reversed(rows))
                    + "};"
                )
        instrument.append(line)
    need(not loads and not select, "missed connection")
    return {
        "run.cc": (HERE / "capture.cc").read_bytes(),
        "input.sv": ("\n".join(instrument) + "\n").encode("ascii"),
        "sites.json": formatted(sites),
    }


def run(mode, dest, prepare=False):
    files = bundle(mode)
    dest.mkdir(exist_ok=False, parents=True)
    for k, b in files.items():
        (dest / k).write_bytes(b)
    if prepare:
        return
    with tempfile.TemporaryDirectory(
        prefix="cone-", ignore_cleanup_errors=True
    ) as folder:
        tmp = Path(folder)
        need(all(not c.isspace() for c in folder), "choose a space-free TMPDIR")
        for name in ("run.cc", "input.sv"):
            (tmp / name).write_bytes(files[name])
        with (dest / "compile.log").open("xb") as log:
            subprocess.run(
                [
                    "verilator",
                    "--cc",
                    "--exe",
                    "--build",
                    "-j",
                    "1",
                    "--top-module",
                    "sv_stopped",
                    "--output-split",
                    "8000",
                    "--output-split-cfuncs",
                    "400",
                    "-CFLAGS",
                    "-O2",
                    "-Wno-fatal",
                    "input.sv",
                    "run.cc",
                ],
                check=True,
                cwd=tmp,
                env={**os.environ, "TMPDIR": folder},
                timeout=7200,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        print("Compiled", mode, flush=True)
        with (dest / "run.log").open("xb") as log:
            subprocess.run(
                [str(tmp / "obj_dir/Vsv_stopped")],
                cwd=dest,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
                timeout=10800,
            )


def responses(mode, dest):
    inputs = bundle(mode)
    for k, b in inputs.items():
        need((dest / k).read_bytes() == b, "altered Verilator input")
    need(
        (dest / "run.log").read_text()
        == "".join(f"COMPLETE {j} 655360\n" for j in range(43)),
        "unfinished run",
    )
    for j in range(43):
        blob = (dest / f"responses-{j}.bin").read_bytes()
        need(len(blob) == 655360, "short capture")
        yield blob


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=MODES)
    cli.add_argument("dest", type=Path)
    cli.add_argument("--prepare", action="store_true")
    args = cli.parse_args()
    run(args.mode, args.dest, args.prepare)
    if args.prepare:
        print("Prepared test only")
        return
    for j, blob in enumerate(responses(args.mode, args.dest)):
        print(j, sha(blob))
    print("Simulated instrumented digital responses only, HOLD")


if __name__ == "__main__":
    main()
