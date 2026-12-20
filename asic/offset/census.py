"""Reconstruct the physical data-line ancestry from the connected netlist."""

import re
from collections import Counter

from .proof import state_map
from .stage import DELAY, require


def circuit(text):
    # Parse only the flat IHP form emitted in the kit or by the mapping recipe.
    # Normalize whitespace in escaped names, never edit the electrical model.
    found = {}
    source = {}
    for kind, instance, body in re.findall(
        r"(?m)^\s*(sg13cmos5l_\w+)\s+(\w+)\s*\(([^;]*)\);", text
    ):
        require(instance not in found, "duplicate instance")
        if kind.startswith(("sg13cmos5l_decap", "sg13cmos5l_fill")):
            continue
        pairs = re.findall(r"\.(\w+)\(([^()]*)\)", body)
        p = {k: re.sub(r"\s+", "", w.strip().lstrip("\\")) for k, w in pairs}
        require(len(p) == len(pairs), "duplicate pin")
        if (
            kind == "sg13cmos5l_antennanp" or re.fullmatch(r"clkload\d+", instance)
        ) and set(p) == {"A"}:
            continue
        outputs = [k for k in p if k in {"Q", "X", "Y", "L_HI", "L_LO"}]
        require(len(outputs) == 1, "cell output " + kind + "/" + instance)
        out = outputs[0]
        wire = p[out]
        require(wire and wire not in source, "duplicate driver " + wire)
        found[instance] = (kind, out, p)
        source[wire] = instance
    require(len(found) > 248, "truncated model")
    return found, source


def census(text):
    state = state_map(text)
    cells, src = circuit(text)
    bybit = {i: name for name, (i, _) in state.items()}
    require(
        {k for k, (_, out, p) in cells.items() if out == "Q"} == set(state),
        "state census",
    )
    stages = {name for name, (kind, _, _) in cells.items() if kind == DELAY}
    # The resizer can add more instances of the same kind for hold repair.
    # Classify them by instance name, then verify every designed connection.
    repairs = {k for k in stages if re.fullmatch(r"hold[0-9]+", k)}
    stages = stages - repairs
    expected = tuple(f"delay_{i:03d}" for i in range(1, 126))
    require(stages == set(expected), "wrong delay population")
    seen = {}
    active = set()

    def visit(w):
        """Return the sets of ordered delay paths from operand zero and state leaves."""
        if w in seen:
            return seen[w]
        require(w not in active, "cycle in data cone")
        active.add(w)
        paths = set()
        parents = set()
        if w in src:
            name = src[w]
            _, out, p = cells[name]
            if out == "Q":
                index = state[name][0]
                parents.add(index)
                if index == 80:
                    paths.add(())
            else:
                for key, v in p.items():
                    if key == out:
                        continue
                    routes, leaves = visit(v)
                    paths.update(routes)
                    parents.update(leaves)
                if name in stages:
                    require(
                        set(p) == {"A", "X"} and len(paths) == 1 and parents == {80},
                        "nonlinear or foreign delay source",
                    )
                    paths = {route + (name,) for route in paths}
        else:
            require(
                re.fullmatch(r"(?:clk|rst_n|ena|ui[o]?_in\[[0-7]\]|1'[hb][01])", w),
                "unidentified data leaf " + w,
            )
        active.remove(w)
        seen[w] = paths, parents
        return paths, parents

    ends = [visit(cells[bybit[j]][2]["D"]) for j in range(124)]
    require(len(ends[79][0]) == 1, "multiple terminal lines")
    line = next(iter(ends[79][0]))
    require(line == expected, "line is not contiguous")
    for j, (paths, leaves) in enumerate(ends):
        depth = 112 if j < 64 else 110 + j - 64 if j < 80 else 0
        if depth:
            require(paths == {line[:depth]}, f"wrong common path at bit {j}")
        else:
            require(not any(paths), "delay feeds a controller")
        if j < 64:
            require(
                j in leaves and all(k >= 64 or k // 8 == j // 8 for k in leaves),
                f"shared or missing lane state at bit {j}",
            )
        elif j < 80:
            require(not any(k < 64 for k in leaves), "lane affects reference")
    return {
        "flops": 124,
        "delays": len(stages),
        "hold_delay_cells": len(repairs),
        "ordered_cells": list(line),
        "fork": line[111],
        "source": bybit[80],
        "arithmetic_bits": 64,
        "tap_depths": list(range(110, 126)),
        "state": [bybit[k] for k in range(124)],
        "cone_nets": len(seen),
        "types": dict(Counter(kind for kind, _, _ in cells.values())),
    }
