"""Recognize the uncomplemented upper storage wires without touching any CAD file."""

import re

from asic.carryline import proof as cells
from manufacturing.records import require

from ..design import WIDTHS

WIRE = re.compile(r"decoded([01])\[(\d+)\]")


def logical(net, width):
    """Return an in-memory bijective relabeling for the Boolean interpreter only."""
    require(type(width) is int and width in WIDTHS, "unexpected width")
    if width != 8:
        return net
    text = net.decode("ascii")
    circuit, drivers = cells.circuit(text)
    registers = {
        name: cells.signal(cells.ports(body)["Q"])
        for name, body in cells.DFF.findall(text)
    }
    require(len(registers) == 142, "incomplete register set")
    changes = {}
    occupied = {w for _, _, pins in circuit.values() for w in pins.values()}
    for name, q in registers.items():
        match = WIRE.fullmatch(q)
        if match is None:
            continue
        lane, index = map(int, match.groups())
        require(
            width <= index < 32 and drivers[q] == name, "protected wire is not an alias"
        )
        target = f"q{lane}[{index}]"
        require(
            target not in occupied
            and target not in changes.values()
            and q not in changes,
            "storage name collision",
        )
        changes[q] = target
    if not changes:
        return net
    require(len(changes) == 48, "partial upper-word renaming")

    def change(m):
        return "\\" + changes.get(m[1], m[1])

    adjusted = re.sub(r"\\(decoded[01]\[\d+\])(?=\s)", change, text)
    back = {v: k for k, v in changes.items()}
    original = re.sub(
        r"\\(q[01]\[\d+\])(?=\s)", lambda m: "\\" + back.get(m[1], m[1]), adjusted
    )
    require(original == text, "non-reversible wire assignment")
    verify, outputs = cells.circuit(adjusted)
    require(
        outputs == {changes.get(k, k): v for k, v in drivers.items()}
        and verify
        == {
            name: (kind, port, {p: changes.get(w, w) for p, w in pins.items()})
            for name, (kind, port, pins) in circuit.items()
        },
        "routing or connectivity changed",
    )
    return adjusted.encode("ascii")
