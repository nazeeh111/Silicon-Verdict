"""Rebuild unconnected fill at the same geometry and compare the parsed database."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from manufacturing.records import TOP, digest, formatted, require

from .. import check, extract, sources, stage

HERE = Path(__file__).resolve().parent
ROOT = sources.ROOT
BUILD = ROOT / "build" / "openrcx"
INPUT = BUILD / "inputs"
REPORT = BUILD / "reports"
MODEL = ROOT / ".work" / "rcx-sg13.rules"
MODEL_HASH = "ffda02d57a6ecb39b02268be9511d89ef072911f17bd2dcd095f3f3cbeb5a905"
IMAGE = "ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07"
PLAN = "db1442d10b6cc96c9b780b5cc660fa985f7a6081bfd535239237dea7565aec80"
LAYERS = {"M2": "Metal2", "M3": "Metal3", "M4": "Metal4", "TM1": "TopMetal1"}
SIZES = {"M2": 1997, "M3": 1961, "M4": 1588, "TM1": 428}
VIEWS = ("ff", "tt", "ss")
NAMES = ("archive", "bare", "filler", "repeat", "scaled")
BLOCK = re.compile(rb"(?ms)^FILLS\s+([0-9]+)\s*;\s*(.*?)^END FILLS[ \t]*\r?\n")
RECT = re.compile(
    rb"\s*-\s+LAYER\s+([A-Za-z0-9]+)\s+RECT\s*\(\s*(\d+)\s+(\d+)\s*\)\s*\(\s*(\d+)\s+(\d+)\s*\)\s*;"
)


def boxes():
    return check.document(check.DEST / "devices" / "rectangles.json", extract.BOXES)


def inspect(rects):
    require({k: len(v) for k, v in rects.items()} == SIZES, "wrong fill layer or count")
    tiles = []
    for k, items in rects.items():
        for xy in items:
            x, y, u, v = xy
            require(
                all(type(t) is int and t % 5 == 0 for t in xy)
                and 0 <= x < u <= 419520
                and 0 <= y < v <= 313740,
                "DEF coordinates",
            )
            tiles.append((LAYERS[k], *xy))
    require(len(tiles) == len(set(tiles)) == 5974, "repeated filler polygon")
    return sorted(tiles)


def base(data):
    require(
        data.count(b"UNITS DISTANCE MICRONS 1000 ;") == 1
        and data.count(b"DIEAREA ( 0 0 ) ( 419520 313740 ) ;") == 1
        and data.count(b"NETS 3157 ;") == 1
        and data.count(b"COMPONENTS 10564 ;") == 1
        and data.count(b"END DESIGN") == 1
        and data.strip().endswith(b"END DESIGN"),
        "different dimensions or inventory",
    )
    return data


def fill(data, rects):
    require(b"FILLS" not in base(data), "pre-existing fill")
    lines = ["FILLS 5974 ;"]
    lines.extend(
        f"    - LAYER {k} RECT ( {x} {y} ) ( {u} {v} ) ;"
        for k, x, y, u, v in inspect(rects)
    )
    lines.append("END FILLS")
    blob = ("\n".join(lines) + "\n").encode("ascii")
    return data.replace(b"END DESIGN", blob + b"END DESIGN")


def parse(data):
    chunks = list(BLOCK.finditer(base(data)))
    require(len(chunks) <= 1, "multiple fill sections")
    if not chunks:
        require(b"FILLS" not in data, "unparsed fill")
        return data, []
    m = chunks[0]
    clean = data[: m.start()] + data[m.end() :]
    require(b"FILLS" not in clean, "unrecognized section")
    rows = []
    body = m[2].strip()
    start = 0
    while start < len(body):
        q = RECT.match(body, start)
        require(q is not None, "unrecognized DEF polygon")
        rows.append((q[1].decode("ascii"), *map(int, q.groups()[1:])))
        start = q.end()
    require(int(m[1]) == len(rows), "truncated fills")
    return clean, sorted(rows)


def compare(defs, rects):
    expected = inspect(rects)
    raw = {}
    for key in ("bare", "filler", "repeat"):
        other, tiles = parse(defs[key])
        require(
            tiles == (expected if key == "filler" else []), "fill round trip " + key
        )
        raw[key] = other
    require(
        raw["bare"] == raw["repeat"] == raw["filler"],
        "non-fill DEF changed on round trip",
    )
    return {
        "unchanged_nonfill": digest(raw["bare"]),
        "shape_count": len(expected),
        "layer_counts": dict(Counter(row[0] for row in expected)),
        "output_def_sha256": {k: digest(v) for k, v in defs.items()},
    }


def material(fetch=False):
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "scope mismatch")
    require(check.construction()["strict_construction"], "unknown placement")
    rec = check.document(check.DEST / "devices" / "density.json", extract.DIAGNOSTIC)
    _, files = sources.inspect("2x2", fetch)
    raw = files["final/def/" + TOP + ".def"]
    rects = boxes()
    streams = extract.construct(files["submission/" + TOP + ".gds"], rec, rects)
    filled = fill(raw, rects)
    require(parse(filled) == (raw, inspect(rects)), "insertion not reversible")
    payload = {
        "bare.def": raw,
        "filler.def": filled,
        "chip.v": files["submission/" + TOP + ".v"],
        "chip.sdc": files["final/sdc/" + TOP + ".sdc"],
        "archive.spef": files["submission/" + TOP + ".nom.spef"],
    }
    ref = json.loads((check.DEST / "implementation.json").read_bytes())
    for obj, key in (
        ("chip.v", "netlist_sha256"),
        ("chip.sdc", "sdc_sha256"),
        ("archive.spef", "spef_sha256"),
    ):
        require(digest(payload[obj]) == ref[key], "unknown historical " + obj)
    doc = {
        "plan": PLAN,
        "image": IMAGE,
        "rules": MODEL_HASH,
        "shape": stage.SIZES["2x2"],
        "stream_digests": {k: digest(v) for k, v in streams.items()},
        "original_and_diagnostic": {k: digest(v) for k, v in payload.items()},
        "stage": "preparation",
        "physical": False,
        "approved": False,
    }
    return payload, json.loads(formatted(doc))


def check_inputs(doc):
    require(
        doc["plan"] == PLAN
        and doc["image"] == IMAGE
        and digest(MODEL.read_bytes()) == MODEL_HASH
        and doc["rules"] == MODEL_HASH
        and doc["physical"] is doc["approved"] is False,
        "process specification",
    )
    for k, v in doc["original_and_diagnostic"].items():
        require(digest((INPUT / k).read_bytes()) == v, "driver input drift " + k)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fetch", action="store_true")
    opt = ap.parse_args()
    data, meta = material(opt.fetch)
    INPUT.mkdir(parents=True, exist_ok=False)
    for k, v in data.items():
        (INPUT / k).write_bytes(v)
    (INPUT / "pin.json").write_bytes(formatted(meta))
    check_inputs(meta)
    print(meta)
