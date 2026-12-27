"""Earliest buffered carry and latest competing input under bounded SDF delays.

One unit is half a picosecond. Each used printed arc or wire is expanded
on both ends; only the positive clock transition clocks the registers.
"""

import ast
from functools import lru_cache
from pathlib import Path

from asic.carryjoint.assay import DelayFile
from characterization.exercise.model import expression
from manufacturing.records import digest, formatted, require

from . import probes

ROOT = Path(__file__).resolve().parent
PLAN = "f9b04b53a7405b0a7a68d91dad3adc72fdfa83dac180acf111b0a962d528f012"
COMMIT = "c54223321dd7779b317322b0a5e78948dd8885a5"
NAMES = {"ff": "fast_1p32V_m40C", "tt": "typ_1p20V_25C", "ss": "slow_1p08V_125C"}
CUT = (("arithmetic_gate", "A"), ("bypass_gate", "A"))
RESERVE = 500


def sdf(doc, corner):
    label = "nom_" + NAMES[corner]
    filename = f"final/sdf/{label}/tt_um_silicon_verdict__{label}.sdf"
    return probes.bound(doc["pin"]["evidence"], filename, doc["sdf_sha256"][corner])


def envelope(ranges, lower):
    """Union over allowed polarities with ±0.5 ps on every contribution."""
    require(ranges and all(0 <= a <= b for a, b in ranges), "negative or absent delay")
    return (
        max(0, 2 * min(a for a, _ in ranges) - 1)
        if lower
        else 2 * max(b for _, b in ranges) + 1
    )


def bounds(net, doc, corner, blob):
    delay = DelayFile(net, doc, corner, blob)
    require(
        blob.count(b"(IOPATH ") == doc["sdf_records"][corner][1]
        and blob.count(b"(INTERCONNECT ") == len(delay.wires),
        "unknown timing syntax",
    )
    active = set()

    def term(wire, n, p, lower, clock=False):
        sides = (0,) if clock else (0, 1)
        values = [
            delay.interconnect(n, p, s) if wire else delay.arcs[n, p, s] for s in sides
        ]
        return (("wire " if wire else "arc ") + n + "/" + p, envelope(values, lower))

    def add(route, item):
        return route[0] + item[1], (*route[1], item)

    def driver(n, p):
        src = net.source(n, p)
        if "." not in src:
            return None, src
        inst, out = src.split(".")
        require(net.out[inst] == out, "wrong driving pin")
        return inst, out

    def buffer(inst):
        # The delay line uses dlygate4sd3_1 cells. Check buffer semantics
        # rather than inferring the function from the name of the cell.
        effect = expression(net.kind[inst], net.out[inst])
        require(
            isinstance(effect, ast.Name)
            and effect.id == "A"
            and net.out[inst] == "X"
            and set(net.pins[inst]) == {"A", "X"},
            "nonbuffer upstream",
        )

    @lru_cache(None)
    def clock(n, p, lower):
        k = ("clock", n, p)
        require(k not in active, "clock cycle")
        active.add(k)
        cell, source = driver(n, p)
        if cell is None:
            require(source == "clk", "unconstrained clock")
            prefix = (0, (("clk", 0),))
        else:
            buffer(cell)
            prefix = add(clock(cell, "A", lower), term(False, cell, "A", lower, True))
        active.remove(k)
        return add(prefix, term(True, n, p, lower, True))

    def launch(n, lower):
        require(n in net.registers and net.out[n] == "Q", "unknown launching register")
        return add(clock(n, "CLK", lower), term(False, n, "CLK", lower))

    def lower_path(n, p):
        k = ("carry", n, p)
        require(k not in active, "carry cycle")
        active.add(k)
        cell, _ = driver(n, p)
        require(cell is not None, "missing carry")
        if cell == net.state[288]:
            prefix = launch(cell, True)
        else:
            buffer(cell)
            prefix = add(lower_path(cell, "A"), term(False, cell, "A", True))
        active.remove(k)
        return add(prefix, term(True, n, p, True))

    latest = {}

    @lru_cache(None)
    def upper(n, p):
        if (n, p) in CUT:
            return None
        k = ("other", n, p)
        require(k not in active, "data cycle")
        active.add(k)
        cell, source = driver(n, p)
        if cell is None:
            require(
                source
                in {"rst_n", "ena"}
                | {f"{word}_in[{b}]" for word in ("ui", "uio") for b in range(8)},
                "unknown data source",
            )
            prefix = (0, ((source, 0),))
        elif cell in net.registers:
            require(cell != net.state[288], "uncovered carry fanout")
            prefix = launch(cell, False)
        else:
            paths = []
            for pin in sorted(net.pins[cell].keys() - {net.out[cell]}):
                up = upper(cell, pin)
                if up is not None:
                    paths.append(add(up, term(False, cell, pin, False)))
            if not paths:
                # A buffered, cut-only input can have no other stimulus.
                # Reject undriven combinational cells.
                require(len(net.pins[cell]) > 1, "unknown constant source")
                prefix = None
            else:
                prefix = max(paths)
        active.remove(k)
        out = None if prefix is None else add(prefix, term(True, n, p, False))
        latest[n + "/" + p] = None if out is None else out[0]
        return out

    early = [lower_path(*port) for port in CUT]
    slow = [upper(net.state[k], "D") for k in range(64)]
    require(all(s is not None for s in slow) and not active, "incomplete data cone")
    lower = min(t for t, _ in early)
    late, witness = max(slow)
    gap = lower - late - RESERVE
    return {
        "corner": corner,
        "sdf": digest(blob),
        "earliest": lower,
        "latest": late,
        "separation": gap,
        "ordered": gap > 0,
        "early_chains": [chain for _, chain in early],
        "late_chain": witness,
        "all_D": [t for t, _ in slow],
        "other_pins": len(latest),
        "arrival_sha256": digest(formatted(latest)),
        "relative_threshold": [gap, lower + late],
    }
