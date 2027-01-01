"""Derive a small panel from a public layout comparison for offline trials."""

import json
from fractions import Fraction as F
from math import gcd

from .. import audit
from .replay import ROOT, SCALE


def example():
    """Use six sparse wires with ambiguous individual signs, in wire-name tie order."""
    model, digest = audit.read(ROOT / "carryfliptile-b108.json.z")
    audit.model(model)
    code = "carryfliptile-b108/revised-initial"
    record = audit.read(ROOT / "observers.json")[0]["results"][code]
    audit.must(record["source_sha256"] == digest, "different example source")
    block = model["changes"]["revised-initial"]
    _, unit, rows, _ = audit.decode(block)
    center = {
        name: F(offset) + F(sum(rows[name].values()), unit)
        for name, offset in zip(block["clocks"], block["fixed"], strict=True)
    }
    eligible = [
        k
        for k, row in rows.items()
        if abs(center[k]) * unit < sum(map(abs, row.values()))
    ]
    wires = sorted(eligible, key=lambda k: (len(rows[k]), k))[:6]
    columns = sorted({j for name in wires for j in rows[name]})
    sub = {k: [F(rows[k].get(j, 0), unit * SCALE) for j in columns] for k in wires}
    doc = {
        "schema": "sv-wire-panel-v1",
        "center_ff": str(sum(center[k] for k in wires) / SCALE),
        "target_ff": [str(sum(t)) for t in zip(*sub.values(), strict=True)],
        "rows_ff": {k: list(map(str, v)) for k, v in sub.items()},
    }
    return (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode()


FIVE = [
    "clk",
    "clknet_0_clk",
    "clknet_5_21__leaf_clk",
    "clknet_5_24__leaf_clk",
    "clknet_5_8__leaf_clk",
]


def compress(center, unit, target, selected):
    """Combine collinear signed generators of the joint response box exactly."""
    names = sorted(selected)
    totals = {}
    for j, t in sorted(target.items()):
        vector = (t, *(selected[k].get(j, 0) for k in names))
        mag = gcd(*vector)
        if not mag:
            continue
        sign = 1 if next(v for v in vector if v) > 0 else -1
        direction = tuple(sign * v // mag for v in vector)
        totals[direction] = totals.get(direction, 0) + mag
    scale = unit * SCALE

    def coeffs(i):
        return [str(F(key[i] * mass, scale)) for key, mass in totals.items()]

    return {
        "schema": "sv-wire-panel-v1",
        "center_ff": str(F(center, scale)),
        "target_ff": coeffs(0),
        "rows_ff": {k: coeffs(i) for i, k in enumerate(names, 1)},
    }


def reserve_example():
    """Keep the full tree score and exactly five candidate observations."""
    model, digest = audit.read(ROOT / "carryfliptile-b108.json.z")
    audit.model(model)
    code = "carryfliptile-b108/revised-bare"
    record = audit.read(ROOT / "observers.json")[0]["results"][code]
    audit.must(record["source_sha256"] == digest, "different example source")
    center, unit, rows, target = audit.decode(model["changes"]["revised-bare"])
    doc = compress(center, unit, target, {k: rows[k] for k in FIVE})
    return (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode()
