"""Exhaust both no-carry images with a decoded sequential Verilator model."""

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from itertools import combinations
from pathlib import Path

from ....check import MODES, formatted, need, sha
from ... import simulate as base
from . import model
from .synthesis import FREEZE, PLAN, put


def fanout(text, mapping):
    """Second structural walk, directly from each decoded D input."""
    roots = {}
    signals = {}
    assignments = {}
    for line in text.splitlines():
        if "always @(posedge BURST)" in line:
            q = line.partition("<=")[0].split()[-1]
            data = line.split(" : ")[1][:-1]
            need(q not in roots and re.fullmatch("n[0-9]+", data), "D-input grammar")
            roots[q] = data
        if "assign " in line:
            lhs, rhs = line.split("assign ")[1].split("=")
            key = lhs.strip()
            need(key not in signals, "duplicate net")
            signals[key] = set(re.findall(r"\bn[0-9]+\b", rhs))
            if "/*" in rhs:
                tag = rhs.split("*/")[0].split()
                need(len(tag) == 5 and tag[1] == "LUT", "unexpected primitive")
                assignments[key] = (tag[1], *map(int, tag[2:]))
    need(
        len(roots) == 144 and len(set(assignments.values())) == len(assignments),
        "storage",
    )
    fan = defaultdict(set)
    for r in mapping:
        todo = [roots[r["q"]]]
        seen = set()
        while todo:
            k = todo.pop()
            if k in seen:
                continue
            seen.add(k)
            if k in assignments:
                fan[k].add(r["address"])
            todo.extend(signals.get(k, ()))
    shared = sorted(
        (k for k, owners in fan.items() if len(owners) >= 2),
        key=assignments.__getitem__,
    )
    return [
        {"q": k, "location": list(assignments[k]), "addresses": sorted(fan[k])}
        for k in shared
    ]


def fixture(trial):
    text = trial.source.decode("ascii")
    sites = fanout(text, trial.mapping)
    need(sites == trial.panel and 2 <= len(sites) <= 63, "intervention support")
    active = {row["q"]: i + 1 for i, row in enumerate(sites)}
    loads = {r["q"]: f"prior[{r['bit']}]" for r in trial.mapping + trial.echoes}
    for k, signal in trial.inputs.items():
        if signal.startswith("cmd"):
            loads[k] = "1'b" + str((47 >> int(signal[-1])) & 1)
        elif re.fullmatch(r"a[0-7]", signal):
            loads[k] = "operand[" + signal[-1] + "]"
        else:
            need(signal in ("armed", "zero", "token"), "controller boundary")
            loads[k] = "1'b1" if signal == "armed" else "1'b0"
    need(len(loads) == 102, "preload")
    sv = []
    for line in text.splitlines():
        if line.startswith("module sv_stopped "):
            sv.extend(
                [
                    line[:-2]
                    + ", preset, operand, prior, site, second_site, data_word, direct_byte, inverse_byte);",
                    "input preset;",
                    "input [7:0] operand, prior;",
                    "input [5:0] site, second_site;",
                    "output [63:0] data_word;",
                    "output [7:0] direct_byte, inverse_byte;",
                ]
            )
            continue
        if "always @(posedge" in line:
            left, right = line.split(" if (")
            reg = right.split("<=")[0].split()[-1]
            if reg in loads:
                line = f"{left} if (preset) {reg} <= {loads.pop(reg)}; else if ({right}"
        if line.startswith("assign "):
            lhs, rhs = line.split(" = ", 1)
            wire = lhs.split()[1]
            if wire in active:
                label = active.pop(wire)
                need("/* LUT" in rhs and rhs.endswith(";"), "site")
                line = f"{lhs} = ({rhs[:-1]}) ^ (site == 6'd{label}) ^ (second_site == 6'd{label});"
        if line == "endmodule":
            for port, items in (
                ("data_word", trial.mapping),
                ("direct_byte", trial.echoes[:8]),
                ("inverse_byte", trial.echoes[8:]),
            ):
                sv.append(
                    "assign "
                    + port
                    + " = {"
                    + ",".join(r["q"] for r in reversed(items))
                    + "};"
                )
        sv.append(line)
    need(not active and not loads, "unconnected controls")
    source = ("\n".join(sv) + "\n").encode("ascii")
    n = len(sites)
    cpp = (base.HERE / "capture.cc").read_bytes()
    need(
        sha(cpp) == "4e9416c3468c8d0915c0e84e9b0c0ae0bdcea9436be7488ae8f2c65dd4c435de",
        "capture source",
    )
    # The private control is not part of this population. Keep only the
    # clean reference check and separate second-disabled negative control.
    code = cpp.decode("ascii")
    for old, new in [
        ("left == 0 || left == 42", "left == 0"),
        ("(correct ^ unsigned(left == 42 && k == 0))", "correct"),
        ("j <= 42", f"j <= {n}"),
        ("j <= 40", f"j < {n}"),
        ("k <= 41", f"k <= {n}"),
        ("seq != 863", f"seq != {len(trial.cases)}"),
        ("case 43", "the first pair"),
    ]:
        need(code.count(old) == 1, "unexpected reference")
        code = code.replace(old, new)
    return {
        "input.sv": source,
        "run.cc": code.encode("ascii"),
        "sites.json": formatted(sites),
    }


def receipt(trial, root, tools):
    files = fixture(trial)
    for name, data in files.items():
        need((root / name).read_bytes() == data, "changed input")
    n = len(trial.panel)
    pairs = [(i, 0) for i in range(n + 1)] + list(combinations(range(1, n + 1), 2))
    expected = "".join(
        f"COMPLETE {i} {a} {b} 655360\n" for i, (a, b) in enumerate(pairs)
    )
    expected += "CONTROL 1 2 SECOND DISABLED 655360\n"
    need(
        pairs == trial.cases
        and (root / "run.log").read_bytes() == expected.encode("ascii"),
        "case inventory",
    )
    need(
        (root / "samples.bin").stat().st_size == len(pairs) * 655360
        and (root / "second-disabled.bin").stat().st_size == 655360,
        "responses",
    )
    need(
        set(tools) == {"verilator", "compiled_test"}
        and all(re.fullmatch("[a-f0-9]{64}", k) for k in tools.values()),
        "tool identities",
    )
    return {
        "mode": trial.mode,
        "plan": PLAN,
        "policies": FREEZE,
        "netlist": sha(trial.source),
        "version": base.VERSION,
        "commands": [base.BUILD, ["./test"]],
        "tools": tools,
        "sites": n,
        "cases": len(pairs),
        "bytes": len(pairs) * 655360,
        "inputs": base.hashes(files),
        "outputs": {
            k: base.digest(root / k)
            for k in ("samples.bin", "second-disabled.bin", "run.log")
        },
        "physical": False,
        "submitted": False,
        "approved": False,
        "decision": "HOLD",
    }


def run(trial, root):
    need(
        subprocess.check_output(["verilator", "--version"], text=True).strip()
        == base.VERSION,
        "wrong simulator",
    )
    files = fixture(trial)
    print(
        trial.mode, "cases", len(trial.cases), "inputs", base.hashes(files), flush=True
    )
    root.mkdir(parents=True, exist_ok=False)
    for k, data in files.items():
        put(root, k, data)
    with tempfile.TemporaryDirectory(
        prefix="sv-remap-", ignore_cleanup_errors=True
    ) as d:
        need(not any(c.isspace() for c in d), "space-free TMPDIR")
        for name in ("input.sv", "run.cc"):
            put(Path(d), name, files[name])
        with (root / "compile.log").open("xb") as fp:
            subprocess.run(
                base.BUILD,
                cwd=d,
                env={**os.environ, "TMPDIR": d},
                stdout=fp,
                stderr=subprocess.STDOUT,
                timeout=10800,
                check=True,
            )
        test = Path(d) / "obj_dir/Vsv_stopped"
        drivers = {
            "verilator": base.digest(Path(shutil.which("verilator"))),
            "compiled_test": base.digest(test),
        }
        print(trial.mode, "compiled", drivers, flush=True)
        with (root / "run.log").open("xb") as fp:
            subprocess.run(
                [str(test)],
                cwd=root,
                stdout=fp,
                stderr=subprocess.STDOUT,
                timeout=36000,
                check=True,
            )
        need(base.digest(test) == drivers["compiled_test"], "changed executable")
    data = receipt(trial, root, drivers)
    put(root, "run.json", formatted(data))
    return data


def verify(trial, root):
    src = (root / "run.json").read_bytes()
    claimed = json.loads(src)
    actual = receipt(trial, root, claimed["tools"])
    need(src == formatted(actual), "receipt")
    return actual


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("pins", type=Path)
    ap.add_argument("capture", type=Path)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    trial = model.Trial(args.mode, args.pins)
    print("control", trial.verify()["byte_updates"], "byte updates", flush=True)
    result = (verify if args.verify else run)(trial, args.capture)
    print(result["mode"], result["bytes"], result["outputs"]["samples.bin"], "HOLD")


if __name__ == "__main__":
    main()
