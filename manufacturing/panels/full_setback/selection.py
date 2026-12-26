"""Build the third-series diagnostic in memory, without touching a released mask."""

import json

from manufacturing.density import combine, place
from manufacturing.extraction import macro
from manufacturing.panels import diagnostic
from manufacturing.records import digest, formatted, require

from ..tile_edge import geometry as geo
from . import inputs as I
from . import patches
from . import series as S

RECORD = S.HOME / "third-stream.json"
MOVES = "08865abdee533e5a76944a070ec5faa22a1d8e6a6cf5ecd63eee26d4d792f40f"
REVISION = "50e6f2ffde4947cbb620a685cc2647b71b01d8c8"


def edge(rectangles):
    return min(min(x, y, I.WIDTH - u, I.HEIGHT - v) for x, y, u, v in rectangles)


def build(base, boxes):
    require(digest(patches.RECORD.read_bytes()) == MOVES, "modified search")
    wires, _, drawn = geo.seeds(base)
    require(drawn == I.AREA and len(wires) == 21573, "different reference")
    status = S.proof(boxes, wires)
    require(
        status == json.loads(patches.RECORD.read_bytes())["result"]
        and status["rectangles_sha256"] == patches.END
        and status["deficit_nm2"] == 10284240
        and status["meets"] is False
        and edge(boxes) == 420,
        "wrong trial or decision",
    )
    old, prior = base[-2:]
    layers = {**old, "M2": [list(r) for r in boxes]}
    original = prior["bare"]
    data, proof = place.insert(original, layers)
    facts = {
        "original": digest(original),
        "diagnostic": digest(data),
        "insert": proof,
        "layers": {
            k: {"count": len(row), "rectangles_sha256": digest(formatted(sorted(row)))}
            for k, row in layers.items()
        },
    }
    require(diagnostic.recover(original, data, facts) == layers, "source preservation")
    streams = macro.controls(facts, original, data)
    require(
        all(layers[k] == old[k] for k in place.LEVELS if k != "M2")
        and combine.measure(boxes) + drawn == status["coverage_nm2"],
        "wrong layers",
    )
    document = {
        "schema": "sv-patch-diagnostic-1",
        "study": I.REV,
        "plan": I.PLAN,
        "revision": REVISION,
        "moves": MOVES,
        "design": geo.SPECIAL,
        "geometry": facts,
        "source_run": base[1],
        "old_copy": digest(prior["filler"]),
        "drawn_nm2": drawn,
        "status": status,
        "setback_nm": edge(boxes),
        "target_nm2": I.TARGET,
        "streams": {k: digest(v) for k, v in streams.items()},
        "approved": False,
        "integrated": False,
        "physical": False,
        "decision": "HOLD",
    }
    return document, layers, streams


def check(fetch=False):
    wires, boxes = patches.run(fetch)
    base = geo.original(geo.SPECIAL)
    require(wires == geo.seeds(base)[0], "recovered wire order")
    doc, layers, streams = build(base, boxes)
    require(formatted(doc) == RECORD.read_bytes(), "changed diagnostic")
    return doc, base, layers, streams


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    doc, _, _, _ = check(args.fetch)
    print(doc["streams"], doc["status"], doc["decision"])
