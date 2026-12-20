"""Bind six DEF route projections, exact operand counts and simulated bank replies."""

import argparse
import gzip
import json
from fractions import Fraction

from asic.carryjoint.trials import put
from firmware import tile_link as protocol
from fpga.carrytile import check as images
from manufacturing.records import digest, require

from .. import check_common, read_loads
from . import maps

PIN = "01129bdc977515d96541eabe677d3e4c30aca8f0d786ab5a0982ea40d65b0a2c"
COMMON = "6a7cfc0d88408afd118d7a0121cddd3acad8afbef53fa9a7a71fa9065bb7ca9b"
FILE = maps.ASSETS / "experiment.js"


def read_map():
    body = (maps.ASSETS / "layouts.js").read_bytes()
    require(digest(body) == PIN, "modified centerlines")
    return json.loads(body.decode().removeprefix(maps.DATA_PREFIX).removesuffix(";\n"))


def unpack(board, corner, initial, end):
    index = board["paths"][corner][initial][end]
    chain = []
    while index:
        parent, wire = board["prefixes"][index - 1]
        require(
            0 <= parent < index and 0 <= wire < len(board["names"]),
            "invalid path reference",
        )
        chain.append(board["names"][wire])
        index = parent
    return chain[::-1]


def loads(mode, board):
    (left, terminals), (right, match) = [
        read_loads.load(read_loads.ROOT, k + "-" + mode) for k in read_loads.LABELS
    ]
    require(terminals == match, "load correspondence")
    values = read_loads.pair(left, right)
    levels = [Fraction(v) * read_loads.SCALE for v in read_loads.THRESHOLDS]
    result = []
    ids = {name: i for i, name in enumerate(board["names"])}
    for name, (a, b, lo) in sorted(values.items()):
        if a * b >= 0:
            continue
        mag = min(abs(a), abs(b))
        # Keep the exact rational values. The threshold classification uses
        # integer arithmetic, even for a printed difference that rounds to zero.
        result.append(
            [
                ids[name],
                str(a),
                str(b),
                sum(x <= mag for x in levels),
                sum(0 < lo and x <= lo for x in levels),
            ]
        )
    for choices in terminals["examples"].values():
        for item in choices.values():
            require(
                unpack(board, "tt", 1, item["end"]) == item["nets"],
                "endpoint net order",
            )
    return {"count": len(values), "opposite": result}


def frames(mode):
    blobs = images.material(mode)
    pairs = json.loads(blobs["frames.json"])["sessions"]
    sample = []
    for k in range(33):
        for initial in (0, 1):
            # Family zero, arithmetic, carry changed. The inhibited control
            # occurs immediately before this request in the serial corpus.
            trial = k * 8 + initial * 4 + 1
            tx, rx = pairs[trial]
            q = (1 << k) - 1
            request = protocol.request(mode, trial, 0, q, q, initial)
            require(
                request.hex() == tx and protocol.expected(mode, request).hex() == rx,
                "different sample frame",
            )
            sample.append([tx, rx])
    return {"sha256": digest(blobs["controller.bin"]), "sample": sample}


def comparison(entry):
    data = {
        "peaks": [r["score_fs"] for r in entry["peaks"]],
        "methods": entry["methods"],
    }
    for policy in ("strict", "cofactor"):
        block = entry[policy]
        rows = []
        for item in block["classes"]:
            c, k, size, order, p, q, loss, vector, bits = item
            require(
                type(size) is int
                and size > 0
                and all(type(x) is int or x is None for x in vector),
                "invalid scoring fields",
            )
            rows.append([c, k, str(size), order, p, q, loss, vector, bits])
        rows.sort(key=lambda v: (v[0], v[1]))
        require(
            all((r[0], r[1]) == divmod(i, 33) for i, r in enumerate(rows))
            and sum(int(t[2]) for t in rows) == 1 << 65,
            "incomplete population",
        )
        data[policy] = rows
    return data


def report():
    boards = read_map()
    raw = gzip.decompress((check_common.ROOT / "common-input.json.gz").read_bytes())
    require(digest(raw) == COMMON, "changed launch classes")
    common = json.loads(raw)
    check_common.audit(common)
    require(
        common["physical"] is common["approved"] is False
        and common["decision"] == "HOLD"
        and common["threshold_fs"] == 50000,
        "wrong evidence tier",
    )
    verified = read_loads.recover()
    panel = {}
    for mode, board in boards.items():
        require(board["mode"] == mode, "layout mismatch")
        model = loads(mode, board)
        require(
            verified["layouts"][mode]["counts"]
            == [
                [
                    sum(v[3] > i for v in model["opposite"]),
                    sum(v[4] > i for v in model["opposite"]),
                ]
                for i in range(len(read_loads.THRESHOLDS))
            ],
            "magnitude census",
        )
        panel[mode] = {"loads": model, "uart": frames(mode)}
    result = {}
    for group, members in maps.audit.PAIRS.items():
        views = common["results"][group]
        result[group] = {
            "modes": members,
            "corners": {k: comparison(v) for k, v in views.items()},
        }
        for index, mode in enumerate(members):
            methods = boards[mode]["methods"]
            require(
                all(
                    (methods if index == 0 else methods[::-1]) == v["methods"]
                    for v in views.values()
                ),
                "lane assignment",
            )
    return {
        "schema": "sv-one-tile-viewer-v1",
        "physical": False,
        "decision": "HOLD",
        "threshold": 50000,
        "experiments": result,
        "panels": panel,
        "cutoffs": read_loads.THRESHOLDS,
        "input_sha256": COMMON,
        "layout_sha256": PIN,
        "load_sha256": read_loads.REPORT,
    }


def run(record=False):
    obj = report()
    source = (
        "const svExperiment="
        + json.dumps(obj, sort_keys=True, separators=(",", ":"))
        + ";\n"
    )
    put(FILE, source.encode(), record)
    print(
        "Verified",
        len(obj["experiments"]) * 3 * 2 * 66,
        "comparisons and",
        len(obj["panels"]) * 66,
        "serial replies",
        digest(source.encode()),
        len(source),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    run(cli.parse_args().record)
