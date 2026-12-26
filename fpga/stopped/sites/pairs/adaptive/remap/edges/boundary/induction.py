"""Prove by one-step induction that a reachable armed state cannot enable the scan.

A small independent checker. Build Boolean tables for the actual decoded
cells, allow every other register and pin to be free, then search for a
transition out of the invariant with unit propagation for all 15 prior cases.
"""

import argparse
import json
import re
from collections import defaultdict, deque
from itertools import product
from pathlib import Path

from ......check import formatted, need, sha
from ......network import INPUTS, ONE, ZERO
from ... import synthesis
from . import formal
from . import images as im


def state(name, tr):
    guard, _ = im.separated(name, tr)
    [(armed, _)] = [(k, v) for k, v in tr.inputs.items() if v == "armed"]
    names = (armed, *guard)
    need(
        len(set(names)) == 4 and all(tr.net.regs[k].clock == "CLK" for k in names),
        "one clock domain",
    )
    # The modeled initialization must be checked on the source, independently
    # of any reset sequence, button level or unmodified UART behavior.
    init = [
        k
        for row in tr.source.decode("ascii").splitlines()
        if row.startswith("reg ")
        for k in re.findall(r"\b(n[0-9]+|TX) = 0\b", row)
    ]
    need(
        len(set(init)) == len(init) == 533 and set(init) == set(tr.net.regs),
        "initial state",
    )
    return names


def evaluate(expr, args):
    if isinstance(expr, str):
        return 1 if expr in ONE else 0 if expr in ZERO else args[expr]
    op = expr[0]
    x = evaluate(expr[1], args)
    if op == "!":
        return x ^ 1
    if op == "?":
        return evaluate(expr[2 if x else 3], args)
    y = evaluate(expr[2], args)
    need(op in ("&", "|"), "operator")
    return x & y if op == "&" else x | y


def tables(tr, signals):
    net = tr.net
    seen = set()
    rows = []

    def relation(key, inputs, func):
        keys = tuple(sorted(set(inputs) - ZERO - ONE))
        need(key not in keys and len(keys) <= 5, "local relation")
        truth = []
        for bits in product((0, 1), repeat=len(keys)):
            truth.append((*bits, func(dict(zip(keys, bits, strict=True)))))
        rows.append(((*keys, key), tuple(truth)))

    def trace(k):
        if k in seen or k in net.regs or k in INPUTS | ZERO | ONE:
            return
        seen.add(k)
        if k in net.alias:
            node = net.alias[k]
            deps = [node]
        else:
            node = net.gates[k].tree
            deps = net.gates[k].inputs
        relation(k, deps, lambda args: evaluate(node, args))
        for dep in deps:
            trace(dep)

    for k in signals:
        r = net.regs[k]
        deps = (k, r.enable, r.reset, r.value, r.data)
        iso = ("?", r.enable, ("?", r.reset, r.value, r.data), k)
        relation("next_" + k, deps, lambda args, expr=iso: evaluate(expr, args))
        for dep in deps:
            trace(dep)
    return rows


def refute(rows, goals):
    """Contradiction is sufficient. Fail closed if propagation is inconclusive."""
    attached = defaultdict(list)
    for j, (keys, _) in enumerate(rows):
        for k in keys:
            attached[k].append(j)
    given = dict(goals)
    queue = deque(range(len(rows)))
    while queue:
        j = queue.popleft()
        keys, truth = rows[j]
        known = [(p, given[k]) for p, k in enumerate(keys) if k in given]
        possible = [row for row in truth if all(row[p] == v for p, v in known)]
        if not possible:
            return len(given)
        for i, key in enumerate(keys):
            if key not in given and all(row[i] == possible[0][i] for row in possible):
                given[key] = possible[0][i]
                queue.extend(attached[key])
    raise ValueError("possible entry into armed scan")


def prove(name, tr):
    targets = state(name, tr)
    rows = tables(tr, targets)
    hazard = (1, 1, 1, 0)
    need((0, 0, 0, 0) != hazard, "base state")
    fixed = {"next_" + k: v for k, v in zip(targets, hazard, strict=True)}
    proof = {}
    for prior in product((0, 1), repeat=4):
        if prior != hazard:
            initial = dict(zip(targets, prior, strict=True))
            proof["".join(map(str, prior))] = refute(rows, {**initial, **fixed})
    return {
        "signals": list(targets),
        "equations": len(rows),
        "assignments_at_contradiction": proof,
    }


def independent(name, tr, taps, root):
    """Cross-check the entire implication at once using Yosys on Verilog."""
    import subprocess

    order = tuple(sorted(tr.net.regs))
    ids = [order.index(k) for k in state(name, tr)]
    source = formal.cut(im.fixture(name, tr, taps)["case.sv"], order)

    def word(key):
        return formal.concat(f"{key}[{i}]" for i in ids)

    shell = f"""
module induction(input wire [532:0] left, input wire CLK,BURST,RX,BTN_N,
 output wire [3:0] before_q, after_q, output wire bad);
 wire [532:0] a;
 wire [2:0] observed;
 step nominal(left,CLK,BURST,RX,BTN_N,6'd0,6'd0,a,observed);
 assign before_q={word("left")};
 assign after_q={word("a")};
 assign bad=(before_q!=4'b1110 && after_q==4'b1110);
endmodule
"""
    script = """read_verilog -sv induction.sv
prep -top induction -flatten
check -assert
sat -verify -prove bad 0 -show before_q,after_q
"""
    root.mkdir(parents=True, exist_ok=False)
    payload = (source + shell).encode("ascii")
    synthesis.put(root, "induction.sv", payload)
    synthesis.put(root, "induction.ys", script.encode("ascii"))
    with (root / "induction.log").open("xb") as fp:
        subprocess.run(
            ["yosys", "-Q", "-T", "-s", "induction.ys"],
            cwd=root,
            stdout=fp,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=1800,
        )
    log = (root / "induction.log").read_bytes()
    need(
        log.count(b"SAT proof finished - no model found: SUCCESS!") == 1,
        "inductive step",
    )
    return sha(payload)


def check(name, out=None):
    tr, taps = im.load(name)
    body = {**im.manifest(), "name": name, "source": sha(tr.source), **prove(name, tr)}
    if out is not None:
        body["verilog"] = independent(name, tr, taps, out)
        synthesis.put(out, "report.json", formatted(body))
    return body


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image", choices=im.NAMES)
    ap.add_argument(
        "--yosys", type=Path, help="also run Yosys, writing into new directories"
    )
    args = ap.parse_args()
    for name in [args.image] if args.image else im.NAMES:
        record = check(name, args.yosys / name if args.yosys else None)
        print(
            "CheckedInvariant",
            json.dumps(record, sort_keys=True, separators=(",", ":")),
            flush=True,
        )
