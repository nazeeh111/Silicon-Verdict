"""Derive a small panel from a public layout comparison for offline trials."""

import json
from fractions import Fraction as F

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
