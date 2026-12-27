"""Reversibly add power metal and compare four drawings of a detached diagnostic."""

import argparse

from manufacturing.density import place, stream
from manufacturing.extraction import macro
from manufacturing.panels import diagnostic
from manufacturing.panels.full_setback import inputs
from manufacturing.records import digest, formatted, require

from . import arrays, grow, independent

RECORD = arrays.HERE / "selection.json"


def append(original, layers):
    filled, proof = place.insert(original, layers)
    facts = {
        "original": digest(original),
        "diagnostic": digest(filled),
        "insert": proof,
        "layers": {
            name: {
                "count": len(rows),
                "rectangles_sha256": digest(formatted(sorted(rows))),
            }
            for name, rows in layers.items()
        },
    }
    require(
        diagnostic.recover(original, filled, facts) == layers, "unrecoverable stream"
    )
    return facts, macro.controls(facts, original, filled)


def build(bare, layers, edits):
    pads = {k: [] for k in place.LEVELS}
    pads["M2"] = sorted([list(edit["new"]) for edit in edits])
    preliminary, stage = append(bare, pads)
    grown = stage["drawing"]
    p, n = (preliminary["insert"][k] for k in ("position", "length"))
    insertion = {"position": p, "length": n, "sha256": digest(grown[p : p + n])}
    require(
        grown[:p] + grown[p + n :] == bare
        and n == 64 * len(edits)
        and sorted(stream.boxes(grown))
        == sorted(stream.boxes(bare) + list(map(tuple, pads["M2"]))),
        "unexpected overlay",
    )
    facts, altered = append(grown, layers)
    models = {
        "bare": bare,
        "expanded": grown,
        "filler": altered["filler"],
        "drawing": altered["drawing"],
    }
    return {
        "power": insertion,
        "fill": facts,
        "digests": {k: digest(v) for k, v in models.items()},
    }, models


def recover(fetch=False, record=False):
    base, layers, prior, wires, fill, locations = arrays.recover(fetch)
    selected = grow.compute(wires, fill, locations)
    report = independent.verify(selected, wires, fill)
    facts, models = build(prior["bare"], layers, selected["selection"]["edits"])
    require(
        facts["fill"]["layers"]["M2"]["count"] == 1109
        and digest(inputs.encode(wires, fill)) == arrays.FRAME,
        "changed fillers",
    )
    doc = {
        **selected,
        "geometry": facts,
        "checks": report,
        "control": {k: digest(v) for k, v in prior.items()},
    }
    buf = formatted(doc)
    if record and not RECORD.exists():
        with RECORD.open("xb") as f:
            f.write(buf)
    require(RECORD.read_bytes() == buf, "geometry changed after commitment")
    return doc, base, layers, models


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    state, *_ = recover(args.fetch, args.record)
    print(state["geometry"]["digests"])
    print(state["checks"], digest(formatted(state)), state["decision"])
