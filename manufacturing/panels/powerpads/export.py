"""Export four marked working copies or verify a folder without reading Git."""

import argparse
import json
from collections import Counter
from pathlib import Path
from struct import iter_unpack

from manufacturing.density import place, stream
from manufacturing.records import digest, formatted, require

from . import arrays, carrier, overlay

NOTICE = """Diagnostic GDS only. HOLD.
The unmodified reference, power-pad change, separate fill and drawing control
are isolated checks. No timing release, foundry approval or submission rights
follow. Keep these copies separate from the original delivery ZIPs.
"""


def title(key):
    return "diagnostic-" + key + ".gds"


def contents(doc):
    return {
        "NOTICE.txt": NOTICE.encode(),
        "selection.json": formatted(doc),
        "SHA256SUMS": "".join(
            f"{value}  {title(k)}\n"
            for k, value in sorted(doc["geometry"]["digests"].items())
        ).encode(),
    }


def remove(blob, info, datatype):
    start, count = info["position"], info["length"]
    body = blob[start : start + count]
    require(
        start > 0
        and 0 < count < len(blob) - start
        and count % 64 == 0
        and (datatype == 0 or digest(body) == info["sha256"]),
        "insertion extent or digest",
    )
    boxes = []
    for s in iter_unpack(">10H10i2H", body):
        require(
            s[:10] == (4, 0x0800, 6, 0x0D02, s[4], 6, 0x0E02, datatype, 44, 0x1003)
            and s[4] in place.LEVELS.values()
            and s[-2:] == (4, 0x1100),
            "unexpected layer or purpose",
        )
        x, y, u, v = s[10], s[11], s[14], s[15]
        require(
            s[10:20] == (x, y, x, v, u, v, u, y, x, y) and x < u and y < v,
            "invalid GDS boundary",
        )
        boxes.append((s[4], x, y, u, v))
    return blob[:start] + blob[start + count :], boxes


def verify_streams(doc, streams):
    geo = doc["geometry"]
    require(
        set(streams) == set(carrier.EXTRACT)
        and {k: digest(v) for k, v in streams.items()} == geo["digests"]
        and digest(streams["bare"]) == arrays.GDS,
        "stream hashes",
    )
    require(
        digest(formatted(doc)) == carrier.SELECTION and doc["decision"] == "HOLD",
        "unbound decision",
    )
    base, coating = remove(streams["filler"], geo["fill"]["insert"], 22)
    unfilled, drawing = remove(streams["drawing"], geo["fill"]["insert"], 0)
    require(
        base == unfilled == streams["expanded"] and coating == drawing,
        "disconnected controls",
    )
    original, conductors = remove(base, geo["power"], 0)
    offset, n = geo["power"]["position"], geo["power"]["length"]
    require(
        digest(base[offset : offset + n]) == geo["power"]["sha256"]
        and original == streams["bare"]
        and Counter(conductors)
        == Counter((10, *x["new"]) for x in doc["selection"]["edits"]),
        "nonreversible power edit",
    )
    require(
        len(arrays.sites(original)) == 160
        and len(stream.boxes(base)) == 21573 + len(conductors),
        "unexpected reference grid",
    )
    return len(conductors), len(coating)


def validate(folder):
    doc = json.loads((folder / "selection.json").read_bytes())
    text = contents(doc)
    files = {title(k) for k in carrier.EXTRACT} | text.keys()
    require(
        {s.name for s in folder.iterdir()} == files
        and all((folder / p).is_file() and not (folder / p).is_symlink() for p in files)
        and all((folder / p).read_bytes() == b for p, b in text.items()),
        "diagnostic inventory or notice",
    )
    return verify_streams(
        doc, {k: (folder / title(k)).read_bytes() for k in carrier.EXTRACT}
    )


def emit(folder, doc, gds):
    require(not folder.exists(), "use an empty, new path")
    prior = verify_streams(doc, gds)
    folder.mkdir(parents=True, exist_ok=False)
    for name, body in {
        **contents(doc),
        **{title(k): v for k, v in gds.items()},
    }.items():
        with (folder / name).open("xb") as f:
            f.write(body)
    require(validate(folder) == prior, "changed after write")
    return prior


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--verify", action="store_true")
    opt = parser.parse_args()
    if opt.verify:
        require(not opt.fetch, "offline folder verification")
        count = validate(opt.folder)
    else:
        require(not opt.folder.exists(), "refusing to overwrite a folder")
        state, _, _, artifacts = overlay.recover(opt.fetch)
        count = emit(opt.folder, state, artifacts)
    print(
        "Recovered reference after removing",
        count[0],
        "pads and",
        count[1],
        "fill rectangles. HOLD.",
    )
