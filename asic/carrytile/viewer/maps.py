"""Project current timing paths onto the archived DEF signal centerlines.

Full symbolic paths are verified before sharing a prefix. All fanout segments
of a reported net are shown. Widths, vias, patches and power rails are omitted.
No timing calculation depends on the rendering.
"""

import argparse
import base64
import json
import re
import struct
from collections import Counter
from itertools import pairwise
from pathlib import Path

from asic.carryjoint.trials import put
from manufacturing.loading import networks
from manufacturing.records import digest, formatted, require, tree

from .. import audit, delivery

FILE = "final/def/tt_um_silicon_verdict.def"
HERE = Path(__file__).resolve().parent
ASSETS = HERE.parents[2] / "docs" / "one-tile"
W, H = 202080, 154980
DATA_PREFIX = "const svLayouts="
PATTERN = re.compile(
    r"(?:\+ ROUTED|NEW) Metal([1-4])(?: TAPER)? \( (\d+) (\d+) \) (.*)"
)
CORNER_ORDER = ("ff", "tt", "ss")


def name(raw):
    return raw.replace("\\", "")


def design(body):
    text = body.decode()
    require(
        "UNITS DISTANCE MICRONS 1000 ;" in text
        and f"DIEAREA ( 0 0 ) ( {W} {H} ) ;" in text,
        "layout dimensions",
    )
    cells = text.split("\nCOMPONENTS ")[1].split("\nEND COMPONENTS")[0].split("    - ")
    placed = {}
    for entry in cells[1:]:
        loc = re.search(r"\+ PLACED \( (\d+) (\d+) \) (?:N|S|FS|FN) ;", entry)
        require(loc, "missing component placement")
        placed[name(entry.split()[0])] = list(map(int, loc.groups()))
    require(len(placed) == int(cells[0].split()[0]), "missing cells")
    blocks = text.split("\nNETS ")[1].split("\nEND NETS")[0].split("    - ")
    nets = {}
    counts = Counter()
    wires = bytearray()
    for index, chunk in enumerate(blocks[1:]):
        label = name(chunk.split()[0])
        terms, lines = chunk.strip().removesuffix(";").split(" + USE ", 1)
        rows = lines.splitlines()
        require(
            label not in nets and (rows[0] == "SIGNAL" or rows[0].startswith("CLOCK")),
            "net identity",
        )
        pins = {
            name(c) + "/" + name(p) for c, p in re.findall(r"\( (\S+) (\S+) \)", terms)
        }
        require(pins and index < 8192, "missing terminals")
        length = 0
        for row in rows[1:]:
            item = PATTERN.fullmatch(row.strip())
            require(item, "unsupported routing " + row[:120])
            metal, x, y = map(int, item.groups()[:3])
            desc = item[4]
            if desc.startswith("Via"):
                require(re.fullmatch(r"Via\d_[XY]{2}", desc), "unknown via")
                counts["vias"] += 1
                continue
            if desc.startswith("RECT"):
                require(
                    re.fullmatch(r"RECT \( -?\d+ -?\d+ -?\d+ -?\d+ \)", desc),
                    "unknown patch",
                )
                counts["patches"] += 1
                continue
            match = re.fullmatch(r"\( (\*|\d+) (\*|\d+)(?: \d+)? \)", desc)
            require(match, "unrecognized route segment")
            u = x if match[1] == "*" else int(match[1])
            v = y if match[2] == "*" else int(match[2])
            require(
                (x == u) != (y == v)
                and 0 <= min(x, u) <= max(x, u) <= W
                and 0 <= min(y, v) <= max(y, v) <= H
                and all(z % 5 == 0 for z in (x, y, u, v)),
                "grid or orientation",
            )
            # 13-bit net index, 2-bit metal index, vertical bit, then x, y,
            # nonzero centerline length. Four little-endian words per segment.
            flag = index * 8 + (metal - 1) * 2 + int(x == u)
            dist = abs(x - u) + abs(y - v)
            wires.extend(
                struct.pack("<4H", flag, min(x, u) // 5, min(y, v) // 5, dist // 5)
            )
            counts["segments"] += 1
            length += dist
        nets[label] = (index, pins, length)
    require(
        len(nets) == int(blocks[0].split()[0]) and len(wires) == 8 * counts["segments"],
        "net count",
    )
    return placed, nets, bytes(wires), dict(counts)


def project(mode, fetch=False):
    pin = delivery.PINS[mode]
    bundle = tree(pin["evidence"], fetch)
    require(
        digest(bundle["manifest.json"]) == pin["manifest_sha256"],
        "wrong layout manifest",
    )
    manifest = json.loads(bundle["manifest.json"])
    raw = bundle[FILE]
    require(
        digest(raw) == manifest["files"][FILE]
        and manifest["head_sha"] == pin["revision"]
        and manifest["html_url"].endswith("/" + pin["run"]),
        "substituted DEF",
    )
    del bundle
    places, nets, wires, stats = design(raw)
    key = "manual-" + mode
    record = networks.load(key, raw=True, fetch=fetch)
    ref = json.loads((networks.check_carry.STORE / key / "summary.json").read_bytes())[
        "terminals"
    ]
    table = record["membership"]
    require(
        digest(formatted(table)) == ref["identity"]["membership"],
        "different path inventory",
    )
    require(len(table["paths"]) == 960, "signed path count")
    for a, b, signal in table["hops"]:
        require(signal in nets and {a, b} <= nets[signal][1], "unmatched pin " + signal)
    words = []
    known = {}

    # id 0 denotes the empty prefix.
    def code(signals):
        i = 0
        for net in signals:
            pair = i, nets[net][0]
            if pair not in known:
                words.append(pair)
                known[pair] = len(words)
            i = known[pair]
        return i

    doc = audit.document(mode)
    regs = doc["registers"]
    root = regs["source"]
    ends = regs["state"][:64]
    target = {c: [[None] * 64, [None] * 64] for c in CORNER_ORDER}
    for c, view, edge, i, label, clocks, links in table["paths"]:
        if view != "arithmetic" or i >= 64:
            continue
        hops = [table["hops"][n] for n in links]
        require(
            hops[0][0] == root + "/Q"
            and hops[-1][1] == ends[i] + "/D"
            and edge in ("rise", "fall")
            and label == "lane_" + str(i // 32),
            "wrong endpoint",
        )
        require(
            all(
                x.rsplit("/", 1)[0] == y.rsplit("/", 1)[0]
                for (_, x, _), (y, _, _) in pairwise(hops)
            ),
            "disconnected cell chain",
        )
        bank = target[c][edge == "fall"]
        require(bank[i] is None, "duplicate endpoint")
        bank[i] = code([n for _, _, n in hops])
    require(
        all(k for raw in target.values() for bank in raw for k in bank),
        "partial route map",
    )
    stats.update(
        nets=len(nets), hops=len(table["hops"]), instances=len(places), paths=384
    )
    print(mode, stats, flush=True)
    return {
        "mode": mode,
        "def": digest(raw),
        "archive": pin["evidence"],
        "source": pin["run"],
        "layout": doc["gds_sha256"],
        "instances": [places[n] for n in [root, *ends]],
        "methods": doc["methods"],
        "names": list(nets),
        "prefixes": words,
        "paths": target,
        "counts": stats,
        "wireHash": digest(wires),
        "wires": base64.b64encode(wires).decode(),
    }


def encode(obj):
    return (
        DATA_PREFIX
        + json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=True)
        + ";\n"
    ).encode()


def run(fetch=False, record=False):
    dest = ASSETS / "layouts.js"
    data = {m: project(m, fetch) for m in delivery.PINS}
    body = encode(data)
    put(dest, body, record)
    print(
        digest(body),
        len(body),
        sum(t["counts"]["segments"] for t in data.values()),
        "segments",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    run(**vars(parser.parse_args()))
