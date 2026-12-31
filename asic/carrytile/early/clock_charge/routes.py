"""Bind each observation to a clock net and every clock sink in its routed DEF."""

import csv
import io
import json
import re
import tarfile
import zlib
from collections import Counter

from .bounds import HERE, MODES, require, sha

PARENT = HERE.parent
DEF = "final/def/tt_um_silicon_verdict.def"
PNL = "final/pnl/tt_um_silicon_verdict.pnl.v"
SIZE = (202080, 154980)
TABLE = HERE / "routes.csv"
TRACK = re.compile(
    r"(?P<first>\+ ROUTED|NEW) Metal([1-4])(?: TAPER)? "
    r"\( ([0-9]+) ([0-9]+)(?: 0)? \) "
    r"(?:\( (\*|[0-9]+) (\*|[0-9]+)(?: 0)? \)|"
    r"(Via[1-3]_[XY][XY])|RECT \( (-?\d+ -?\d+ -?\d+ -?\d+) \))"
)


def wire(lines):
    segments = []
    via_count = patch_count = 0
    for i, line in enumerate(lines):
        m = TRACK.fullmatch(line.strip())
        require(m is not None, "unknown clock route " + line[:150])
        first, layer, a, b, c, d, via, rect = m.groups()
        require((i == 0) == (first == "+ ROUTED"), "missing or repeated route")
        x, y = int(a), int(b)
        require(
            0 <= x <= SIZE[0] and 0 <= y <= SIZE[1], "via or route start outside tile"
        )
        if via:
            via_count += 1
        elif rect:
            patch_count += 1
        else:
            u = x if c == "*" else int(c)
            v = y if d == "*" else int(d)
            require(
                (u == x) != (v == y) and 0 <= u <= SIZE[0] and 0 <= v <= SIZE[1],
                "invalid route",
            )
            segments.append((int(layer), x, y, u, v))
    require(segments, "no centerlines")
    return {
        "lines": segments,
        "vias": via_count,
        "patches": patch_count,
        "length_nm": sum(abs(x - u) + abs(y - v) for _, x, y, u, v in segments),
    }


def decode(raw, tree):
    require(
        "UNITS DISTANCE MICRONS 1000 ;" in raw
        and "DIEAREA ( 0 0 ) ( 202080 154980 ) ;" in raw,
        "wrong size",
    )
    decl, body = raw.split("\nNETS ", 1)[1].split("\nEND NETS", 1)[0].split(";", 1)
    nets = [x.strip() for x in body.split(";") if x.strip()]
    require(int(decl) == len(nets), "NETS inventory")
    records = {}
    drivers = {}
    loads = {}
    for entry in nets:
        head, *rows = entry.splitlines()
        if " + USE CLOCK" not in head:
            continue
        pins, attr = head.split(" + USE CLOCK")
        require(attr in ("", " + NONDEFAULTRULE CTS_NDR_0"), "clock attributes")
        name = pins.split()[1]
        require(name in tree and name not in records, "clock identities")
        pairs = re.findall(r"\( ([^ ]+) ([^ ]+) \)", pins)
        require(
            pins.strip()
            == "- " + name + " " + " ".join(f"( {x} {y} )" for x, y in pairs),
            "unread clock pins",
        )
        require(len(pairs) == len(set(pairs)), "duplicate endpoint")
        inputs = []
        outputs = []
        receivers = []
        for cell, pin in pairs:
            if pin == "CLK":
                receivers.append(cell)
            elif (cell, pin) == ("PIN", "clk") or pin == "X":
                outputs.append(cell)
            else:
                require(pin == "A", "unexpected clock use")
                inputs.append(cell)
        require(
            len(outputs) == 1 and (outputs[0] == "PIN") == (name == "clk"),
            "clock driver",
        )
        require(sorted(receivers) == tree[name]["sinks"], "register mismatch")
        drivers[name] = outputs[0]
        loads[name] = inputs
        records[name] = wire(rows)
    require(
        set(records) == set(tree) and len(set(drivers.values())) == len(tree),
        "missing clock",
    )
    for name, record in tree.items():
        children = [drivers[child] for child, v in tree.items() if v["parent"] == name]
        require(
            sorted(loads[name]) == sorted(children + record["loads"]),
            "clock-tree mismatch",
        )
        records[name].update(
            driver=drivers[name], sinks=len(record["sinks"]), children=len(children)
        )
    require(sum(d["sinks"] for d in records.values()) == 142, "wrong register count")
    return records


def design(mode):
    home = PARENT / "records" / mode
    note = json.loads((home / "delivery.json").read_bytes())
    data = json.loads(zlib.decompress((HERE / (mode + ".json.z")).read_bytes()))
    blob = (home / "delivery.tar.xz").read_bytes()
    require(
        sha(blob) == note["archive_sha256"]
        and note["decision"] == "HOLD"
        and note["physical"] is note["approved"] is False,
        "delivery mismatch",
    )
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:xz") as archive:
        require(
            archive.getnames().count(DEF) == archive.getnames().count(PNL) == 1,
            "missing or repeated DEF or PNL",
        )
        raw = archive.extractfile(DEF).read()
        original = archive.extractfile(PNL).read()
        require(
            sha(raw) == note["files"][DEF]
            and sha(original) == note["files"][PNL] == data["netlist"],
            "netlist or layout mismatch",
        )
    return decode(raw.decode("ascii"), data["tree"]), sha(raw)


def coverage(doc, book):
    """A free pin saves a slot iff it occurs in at least one minimum set."""
    count = doc["minimum"]
    good = [tuple(k.split(",")) for k, record in book.items() if record[0] == "yes"]
    require(
        len(good) == doc["search"][-1]["successes"]
        and all(len(xs) == count for xs in good),
        "invalid schedule lengths",
    )
    occurs = Counter(label for case in good for label in case)
    require(dict(occurs) == doc["appearances"], "placement census")
    return count - int(occurs["clk"] > 0), good


def build():
    obs = json.loads((HERE / "observers.json").read_bytes())
    packet = zlib.decompress((HERE / "witnesses.json.z").read_bytes())
    require(sha(packet) == obs["proof_sha256"], "changed certificates")
    proof = json.loads(packet)
    output = io.StringIO(newline="")
    w = csv.writer(output, lineterminator="\n")
    w.writerow(
        (
            "contrast",
            "wire",
            "driver",
            "sinks",
            "children",
            "length_nm",
            "vias",
            "patches",
            "minimum_sets",
            "containing_wire",
            "mandatory",
            "example",
            "extra_if_pin_known",
            "def_sha256",
        )
    )
    for mode in MODES:
        routes, stamp = design(mode)
        for key, doc in obs["results"].items():
            if key.split("/")[0] != mode:
                continue
            additional, sets = coverage(doc, proof[key])
            require(set(doc["appearances"]) <= routes.keys(), "wire missing from DEF")
            print(
                key,
                len(routes),
                "wires",
                len(sets),
                "sets",
                additional,
                "extra with pin known",
                flush=True,
            )
            for name, info in sorted(routes.items()):
                w.writerow(
                    (
                        key,
                        name,
                        info["driver"],
                        info["sinks"],
                        info["children"],
                        info["length_nm"],
                        info["vias"],
                        info["patches"],
                        len(sets),
                        doc["appearances"].get(name, 0),
                        int(name in doc["mandatory"]),
                        int(name in doc["example"]),
                        additional,
                        stamp,
                    )
                )
    return output.getvalue().encode()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    body = build()
    if args.save:
        with TABLE.open("xb") as stream:
            stream.write(body)
    require(body == TABLE.read_bytes(), "different route inventory")
    print("DEF check", sha(body))
