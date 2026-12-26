"""Account for every site of each final routed macro, including filler cells."""

import argparse
import json
import re
import zlib
from collections import Counter
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen

from characterization.library import CMOS, FIVE, verify
from manufacturing.records import TOP, digest, formatted, require

from .. import audit as original
from ..density78 import delivery as repeat
from . import delivery as above

OUT = Path(__file__).resolve().parent / "records" / "sites.json.z"
LEF = "lef/sg13cmos5l_stdcell.lef"
SITE = 480
HEIGHT = 3780
COLUMNS = 409
NROWS = 39


def widths(raw):
    require(digest(raw) == FIVE["files"][LEF], "changed cell descriptions")
    text = raw.decode()
    require(
        re.search(
            r"(?s)SITE\s+CoreSite\s+CLASS\s+CORE\s*;\s+SYMMETRY\s+Y\s*;\s+SIZE\s+0\.48 BY 3\.78\s*;",
            text,
        ),
        "unexpected site",
    )
    out = {}
    for section in text.split("\nMACRO ")[1:]:
        kind = section.splitlines()[0].strip()
        (width,) = re.findall(r"(?m)^  SIZE ([0-9.]+) BY 3\.78 ;$", section)
        sites = Decimal(width) * 1000 / SITE
        require(
            kind not in out
            and sites == int(sites) > 0
            and all(
                x in section
                for x in ("  ORIGIN 0 0 ;", "  SITE CoreSite ;", "  SYMMETRY X Y ;")
            ),
            "cell geometry",
        )
        out[kind] = int(sites)
    require(len(out) == 84, "incomplete LEF")
    return out


def components(body):
    text = body.decode("ascii")
    require(
        text.count("UNITS DISTANCE MICRONS 1000 ;") == 1
        and "DIEAREA ( 0 0 ) ( 202080 154980 ) ;" in text,
        "different die",
    )
    lines = [s for s in text.splitlines() if s.startswith("ROW ")]
    for i in range(NROWS):
        ori = "N" if i % 2 == 0 else "FS"
        require(
            lines[i]
            == f"ROW ROW_{i} CoreSite 2880 {HEIGHT * (i + 1)} {ori} DO {COLUMNS} BY 1 STEP {SITE} 0 ;",
            "row grid",
        )
    require(
        len(lines) == NROWS
        and 2880 + SITE * COLUMNS <= 202080
        and HEIGHT * (NROWS + 1) <= 154980,
        "extent",
    )
    ((n, block),) = re.findall(r"(?ms)^COMPONENTS (\d+) ;\n(.*?)^END COMPONENTS$", text)
    rows = []
    for line in block.splitlines():
        m = re.fullmatch(
            r"\s*- (\S+) (\w+) (?:\+ SOURCE (?:TIMING|DIST) )?\+ (?:PLACED|FIXED) \( (\d+) (\d+) \) (N|FN|S|FS) ;",
            line,
        )
        require(m is not None, "unrecognized placed component " + line[:80])
        name, kind, x, y, orient = m.groups()
        rows.append([name, kind, int(x), int(y), orient])
    require(len(rows) == int(n), "component count")
    return rows


def check(rows, sizes, doc):
    """Sort intervals along each row. A legal tiling starts at 0 and ends at 409."""
    bands = [[] for _ in range(NROWS)]
    origins = {}
    directions = Counter()
    for name, kind, x, y, orientation in rows:
        require(
            name not in origins and kind in sizes and type(x) is type(y) is int,
            "duplicate name or uncharacterized cell",
        )
        j, r = divmod(y - HEIGHT, HEIGHT)
        i, s = divmod(x - 2880, SITE)
        require(
            r == s == 0 and 0 <= j < NROWS and 0 <= i <= COLUMNS - sizes[kind],
            "out of bounds or off grid",
        )
        require(
            orientation in (("FS", "S") if j % 2 else ("N", "FN")), "supply orientation"
        )
        bands[j].append((i, i + sizes[kind]))
        origins[name] = [x, y, orientation]
        directions[orientation] += 1
    for band in bands:
        stop = 0
        for a, b in sorted(band):
            require(a == stop and a < b, "overlap or empty site")
            stop = b
        require(stop == COLUMNS, "unaccounted row end")
    layout = doc["placement"]
    marked = dict(
        zip(doc["registers"]["state"], layout["state_origins_nm"], strict=True)
    )
    marked.update(layout["calibration_origins_nm"])
    require(
        len(rows) == layout["total_components"]
        and len(marked) == 285
        and all(origins.get(n) == v for n, v in marked.items()),
        "state or tap location",
    )
    return {
        "cells": len(rows),
        "orientations": dict(directions),
        "sites": COLUMNS * NROWS,
        "rows": len(bands),
        "marked": len(marked),
        "def": layout["def_sha256"],
    }


def original_def(doc):
    uri = f"https://raw.githubusercontent.com/nazeeh111/Silicon-Verdict/{doc['pin']['evidence']}/final/def/{TOP}.def"
    with urlopen(uri, timeout=75) as f:
        raw = f.read(5_000_000)
    require(digest(raw) == doc["placement"]["def_sha256"], "unverified final DEF")
    return components(raw)


def source(pair, m):
    raw = (pair.stage.HERE / "records" / (m + "-delivery.json.z")).read_bytes()
    doc = json.loads(zlib.decompress(raw))
    require(
        doc["pin"] == pair.PINS[m]
        and doc["plan"] == pair.stage.PLAN
        and doc["decision"] == "HOLD",
        "build",
    )
    return doc


def run(record=False, fetch=False):
    require(not record or fetch, "fetch the full DEFs before exporting")
    if fetch:
        verify(True)
    if record:
        dataset = {
            "physical": False,
            "approved": False,
            "schema": "sv-all-sites-1",
            "lef": FIVE["files"][LEF],
            "widths": widths((CMOS / LEF).read_bytes()),
            "layouts": {},
        }
    else:
        dataset = json.loads(zlib.decompress(OUT.read_bytes()))
    require(
        dataset["schema"] == "sv-all-sites-1"
        and dataset["lef"] == FIVE["files"][LEF]
        and dataset["physical"] is dataset["approved"] is False,
        "site evidence",
    )
    sizes = dataset["widths"]
    if fetch:
        require(sizes == widths((CMOS / LEF).read_bytes()), "library mismatch")
    result = {}
    for pair in (repeat, above):
        for mode in pair.stage.MODES:
            doc = source(pair, mode)
            key = f"{mode}-{pair.stage.TARGET}"
            if pair is repeat:
                require(
                    original.document(mode)["placement"] == doc["placement"],
                    "76% input mismatch",
                )
            if record:
                dataset["layouts"][key] = original_def(doc)
            rows = dataset["layouts"][key]
            if fetch and not record:
                require(rows == original_def(doc), "different component list")
            result[key] = check(rows, sizes, doc)
            print(key, result[key], flush=True)
    require(dataset["layouts"].keys() == result.keys(), "incomplete layouts")
    if record:
        with OUT.open("xb") as f:
            f.write(zlib.compress(formatted(dataset), 9))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--fetch", action="store_true")
    run(**vars(p.parse_args()))
