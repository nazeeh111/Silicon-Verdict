"""Recreate the pinned CMOS5L digital template directory and compare exact outlines."""

import argparse
import json
import re
import subprocess
from decimal import Decimal
from hashlib import sha1
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.records import digest, formatted, require

from . import stage

REV = "a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd"
PROJECT = "https://github.com/TinyTapeout/tt-support-tools.git"
SUB = "tech/ihp-sg13cmos5l"
TREE = "773a4bf74ed5f05899b73851ee10adcc040b96da"
RECORD = stage.ROOT / "templates.json"
LOCK = "8ab25c355919f3a94bd597b8ccb33180ae4b1b75057e78e0b15f50daa0f8da2a"


def tree_signature(entries):
    # Git hashes the bytes "tree length NUL" followed by ordered mode/name/object triples.
    data = b"".join(
        mode.encode() + b" " + name.encode() + b"\0" + bytes.fromhex(oid)
        for mode, name, oid in entries
    )
    return sha1(
        b"tree " + str(len(data)).encode() + b"\0" + data, usedforsecurity=False
    ).hexdigest()


def derive(repo):
    def git(*args):
        return subprocess.check_output(["git", "-C", repo, *args])

    def read(key):
        return git("show", REV + ":" + key)

    require(
        git("rev-parse", REV + ":" + SUB + "/def").decode().strip() == TREE,
        "unexpected floorplan directory",
    )
    items = []
    for line in git("ls-tree", "-z", REV + ":" + SUB + "/def").split(b"\x00")[:-1]:
        meta, name = line.decode().split("\t")
        mode, kind, oid = meta.split()
        require(kind in ("tree", "blob"), "foreign object")
        items.append([mode.lstrip("0"), name, oid])
    require(tree_signature(items) == TREE, "missing template entry")
    tech = read("tech.py")
    helper = read("librelane_utils.py")
    sizes = read(SUB + "/tile_sizes.yaml")
    text = tech.decode()
    base = text.split("class IHPG2Tech(Tech):")[1].split(
        "class IHPCmos5lTech(IHPG2Tech):"
    )
    require(
        len(base) == 2
        and 'def_suffix = "pgvdd"' in base[0]
        and "def_suffix" not in base[1].split("class GF180MCUDTech")[0]
        and b'"FP_DEF_TEMPLATE": f"{tech_dir}/def/tt_block_{tiles}_{tech.def_suffix}.def"'
        in helper,
        "different shape lookup",
    )
    names = {x[1] for x in items}
    cases = {}
    for shape, expected in stage.SIZES.items():
        (x,) = re.findall(r"(?m)^" + shape + r': "0 0 (\S+) ([^"]+)"$', sizes.decode())
        require(
            tuple(Decimal(t) * 1000 for t in x) == expected, "unregistered tile size"
        )
        filename = f"tt_block_{shape}_pgvdd.def"
        found = None
        if filename in names:
            payload = read(SUB + "/def/" + filename)
            w, h = expected
            require(
                b"UNITS DISTANCE MICRONS 1000 ;" in payload
                and f"DIEAREA ( 0 0 ) ( {w} {h} ) ;".encode() in payload
                and b"PINS 43 ;" in payload,
                "inconsistent digital template",
            )
            found = digest(payload)
        cases[shape] = {
            "footprint_nm": list(expected),
            "filename": filename,
            "sha256": found,
        }
    return {
        "tools": REV,
        "directory": TREE,
        "entries": items,
        "reader_sha256": digest(helper),
        "tech_sha256": digest(tech),
        "table_sha256": digest(sizes),
        "cases": cases,
    }


def verify():
    raw = RECORD.read_bytes()
    require(digest(raw) == LOCK, "different template screen")
    obj = json.loads(raw)
    names = {v[1] for v in obj["entries"] if v[0] == "100644"}
    require(
        tree_signature(obj["entries"]) == TREE == obj["directory"]
        and obj["tools"] == REV
        and set(obj["cases"]) == set(stage.SIZES),
        "tool identity",
    )
    for name, trial in obj["cases"].items():
        require(
            trial["filename"] == f"tt_block_{name}_pgvdd.def"
            and tuple(trial["footprint_nm"]) == stage.SIZES[name]
            and (trial["filename"] in names) == bool(trial["sha256"]),
            "template presence",
        )
    return {name for name, row in obj["cases"].items() if row["sha256"]}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    m = p.add_mutually_exclusive_group()
    m.add_argument("--checkout", type=Path)
    m.add_argument("--fetch", action="store_true")
    opts = p.parse_args()
    if opts.fetch:
        build = stage.monitor.ROOT / "build"
        build.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=build, ignore_cleanup_errors=True) as d:
            subprocess.run(["git", "init", "--quiet", d], check=True)
            subprocess.run(
                ["git", "-C", d, "fetch", "--no-tags", "--depth=1", PROJECT, REV],
                check=True,
            )
            require(
                formatted(derive(Path(d))) == RECORD.read_bytes(),
                "different remote templates",
            )
    if opts.checkout:
        require(
            formatted(derive(opts.checkout)) == RECORD.read_bytes(),
            "changed local templates",
        )
    print(
        "Among registered shapes",
        sorted(verify()),
        "have a pinned digital floorplan. No acceptance implied.",
    )
