"""Switch-level check of stable logic and SPICE deck pin ordering.

This ignores analog thresholds, stored charge and timing. It is intended to
catch a swapped cell, pin, or condition in a deck even when the RTL proof passes.
"""

from itertools import product

from .inputs import check, inputs

FUNCTIONS = {
    "and2_1": lambda a, b: a & b,
    "or2_1": lambda a, b: a | b,
    "and3_1": lambda a, b, c: a & b & c,
    "a21o_1": lambda a, b, c: (a & b) | c,
    "maj3_1": lambda a, b, c: int(a + b + c >= 2),
    "inv_1": lambda a: 1 - a,
    "buf_2": lambda a: a,
}


def transistor_table(text):
    rows = text.splitlines()
    header = next(line for line in rows if line.startswith(".subckt ")).split()
    name = header[1].split("__")[-1]
    pins = header[2:-5]
    check(header[-5:-1] == ["VGND", "VNB", "VPB", "VPWR"], "Unexpected body pin order")
    output = header[-1]
    devices = []
    for line in rows:
        if line.startswith("X"):
            _, d, g, s, bulk, flavor, *_ = line.split()
            active = {"sky130_fd_pr__nfet_01v8": 1, "sky130_fd_pr__pfet_01v8_hvt": 0}[
                flavor
            ]
            check(bulk == ("VNB" if active else "VPB"), "Body polarity")
            devices.append((d, g, s, active))
    levels = {}
    for bits in product((0, 1), repeat=len(pins)):
        known = dict(zip(pins, bits, strict=True)) | {"VGND": 0, "VPWR": 1}
        # A voltage can propagate only through an already driven gate.
        # No level is inferred from an undriven, floating drain.
        while True:
            before = known.copy()
            for d, g, s, active in devices:
                if known.get(g) != active:
                    continue
                if d in known and s in known:
                    check(known[d] == known[s], "Conflicting digital drivers")
                elif d in known:
                    known[s] = known[d]
                elif s in known:
                    known[d] = known[s]
            if known == before:
                break
        check(all(g in known for _, g, _, _ in devices), "Undriven gate")
        expected = FUNCTIONS[name](*bits)
        check(known.get(output) == expected, ("Wrong device truth table", name, bits))
        levels[bits] = known[output]
    return name, levels


def logic_tables(files):
    return dict(
        transistor_table(files[f"sky130_fd_sc_hd__{key}.spice"]) for key in FUNCTIONS
    )


def evaluate_instances(deck, tables, inputs):
    """Collapse top-level wire resistances, then evaluate each physical pin tuple."""
    devices = []
    joins = []
    inside = False
    seen = set()
    for row in deck.splitlines():
        fields = row.lower().split()
        if not fields or fields[0].startswith("*"):
            continue
        kind = fields[0]
        if kind == ".subckt":
            inside = True
        elif kind == ".ends":
            inside = False
        elif inside:
            continue
        elif kind == ".control":
            break
        elif kind.startswith("r"):
            joins.append(fields[1:3])
        elif kind.startswith("x"):
            check(kind not in seen, "Duplicate instance")
            seen.add(kind)
            name = fields[-1].split("__")[-1]
            data = fields[1:-6]
            ref = fields[-6:-2]
            check(
                ref[0:2] == ["0", "0"] and ref[2] == ref[3] and ref[2] != "0",
                "Cell power pins",
            )
            devices.append((name, data, fields[-2]))
    check(devices, "No top-level standard cells")
    result = inputs.copy()
    check(len({r[-1] for r in devices}) == len(devices), "Shared cell output")
    while True:
        old = len(result)
        for x, y in joins:
            if x in result:
                check(result.setdefault(y, result[x]) == result[x], "Shorted wire")
            if y in result:
                check(result.setdefault(x, result[y]) == result[y], "Shorted wire")
        for name, signals, out in devices:
            if all(k in result for k in signals):
                bits = tuple(result[k] for k in signals)
                check(bits in tables[name], ("Pin order", name, bits))
                v = tables[name][bits]
                check(result.setdefault(out, v) == v, "Crossed cell output")
        if len(result) == old:
            break
    check(all(out in result for _, _, out in devices), "Floating path")
    return result


def verify_first(deck, tables):
    for a, b in product((0, 1), repeat=2):
        levels = evaluate_instances(deck, tables, {"a": a, "b": b, "k0": 0, "k1": 1})
        for k in [0, 1]:
            for name in ("sop", "pos"):
                check(levels[f"n{name}{k}y"] == (a + b + k) // 2, "Carry pin map")


def verify_preview(deck, tables):
    for a, b in product((0, 1), repeat=2):
        levels = evaluate_instances(deck, tables, {"a": a, "b": b, "zero": 0, "one": 1})
        for u, v in product((0, 1), repeat=2):
            for name in ("sum", "product", "majority"):
                check(
                    levels[f"{name}{u}{v}y"] == (a + b + u * v) // 2,
                    "Partial-product pin map",
                )


if __name__ == "__main__":
    from .electrical import netlist
    from .geometry import enhanced, layouts
    from .models import library

    public = inputs()
    tables = logic_tables(public)
    check(tables == logic_tables(enhanced(public, layouts())), "Geometry changed logic")
    fixture = netlist(1000, 1720, "fine", library(public, {"and2_1", "or2_1"}))[0]
    verify_first(fixture, tables)
    print(
        "Switch-level pin checks",
        sum(len(v) for v in tables.values()),
        "cell input assignments and 16 carry outputs passed.",
    )
