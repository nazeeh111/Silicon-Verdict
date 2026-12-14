"""A geometric path witness for a missing branch in a routed signal description.

Only parse the actual Manhattan centerlines and via shapes used here. Never
connect a crossing on a different layer or infer a wire from a common name.
Ignoring width and extra rectangles gives a sufficient path test only.
"""

import argparse
import json
import re
from collections import defaultdict, deque
from decimal import Decimal
from pathlib import Path

import adaptive_check
import binding
import interconnect
import net_check
import programs as p
from programs import DATA, encoded, require

NET = "arithmetic.a[0]"
SOURCE = "bankA0:Q"
LOST = "_159_:B"
FILE = "witness.json"
RAW = "audit/k27x31_signed.json"


def nm(v):
    scaled = Decimal(v) * 1000
    require(scaled.is_finite() and scaled == int(scaled), "fraction of database unit")
    return int(scaled)


def single(text, pattern):
    matches = re.findall(pattern, text, re.MULTILINE)
    require(len(matches) == 1, "missing or ambiguous record " + pattern[:50])
    return matches[0]


def macro_pin(abstract, cell, term, x, y, orient):
    section = single(
        abstract,
        r"^MACRO " + re.escape(cell) + r"\n([\s\S]*?)^END " + re.escape(cell) + r"$",
    )
    require(single(section, r"^\s*ORIGIN (.*?) ;$") == "0 0", "nonzero cell origin")
    width, height = map(nm, single(section, r"^\s*SIZE (\S+) BY (\S+) ;$"))
    port = single(
        section, r"^  PIN " + term + r"\n([\s\S]*?)^  END " + term + r"$"
    ).split("    PORT\n")
    require(
        len(port) == 2
        and single(port[1], r"^\s*LAYER (\w+) ;$") == "Metal1"
        and "POLYGON" not in port[1],
        "pin layer",
    )
    rects = []
    for row in re.findall(r"^\s*RECT (.+?) ;$", port[1], re.MULTILINE):
        a, b, c, d = map(nm, row.split())
        require(
            0 <= a < c <= width
            and 0 <= b < d <= height
            and orient in ("N", "FN", "S", "FS"),
            "cell rectangle",
        )
        if orient in ("FN", "S"):
            a, c = width - c, width - a
        if orient in ("FS", "S"):
            b, d = height - d, height - b
        rects.append([x + a, y + b, x + c, y + d])
    require(rects, "no pin shapes")
    return rects


def layers(technology, via, level):
    entry = single(
        technology,
        r"^Via\s+"
        + re.escape(via)
        + r" DEFAULT\n([\s\S]*?)^  END "
        + re.escape(via)
        + r"$",
    )
    planes = re.findall(r"^\s*LAYER (\S+) ;$", entry, re.MULTILINE)
    require(
        planes == ["Metal" + str(level), "Via" + str(level), "Metal" + str(level + 1)],
        "via planes",
    )
    shapes = re.findall(r"^\s*RECT (.+?) ;$", entry, re.MULTILINE)
    require(len(shapes) == 3, "via shape")
    for shape in shapes:
        a, b, c, d = map(nm, shape.split())
        require(a < 0 < c and b < 0 < d, "via center absent")
    return planes


def extract(design, library, technology):
    require("UNITS DISTANCE MICRONS 1000 ;" in design, "database unit")
    _first, *signals = (
        design.split("\nEND SPECIALNETS\n")[1].split("\nEND NETS")[0].split("    - ")
    )
    (net,) = [line for line in signals if net_check.unquote(line.split()[0]) == NET]
    conn, route = net.strip().removesuffix(";").strip().split("+ USE SIGNAL\n")
    pins = {}
    for inst, term in re.findall(r"\( (\w+) (\w+) \)", conn):
        macro, x, y, orientation = single(
            design,
            r"^    - "
            + re.escape(inst)
            + r" (\w+) \+ PLACED \( (\d+) (\d+) \) (\w+) ;$",
        )
        pins[inst + ":" + term] = {
            "cell": macro,
            "orientation": orientation,
            "origin": [int(x), int(y)],
            "rectangles": macro_pin(library, macro, term, int(x), int(y), orientation),
        }
    require(sorted(pins) == net_check.def_nets(design)[NET], "not all DEF terminals")
    wires = []
    vias = []
    ignored = 0
    for raw in route.splitlines():
        m = re.fullmatch(
            r"(?:\+ ROUTED|NEW) Metal(\d) \( (\d+) (\d+) \) (.*)", raw.strip()
        )
        require(m is not None, "unparsed route")
        layer, x, y = map(int, m.groups()[:3])
        end = m[4]
        if end.startswith("("):
            a, b = single(end, r"^\( (\*|\d+) (\*|\d+) \)$")
            a, b = x if a == "*" else int(a), y if b == "*" else int(b)
            require((x == a) != (y == b), "not a wire")
            wires.append([layer, x, y, a, b])
        elif end.startswith("Via"):
            vias.append(
                {
                    "layer": layer,
                    "center": [x, y],
                    "name": end,
                    "planes": layers(technology, end, layer),
                }
            )
        else:
            require(
                re.fullmatch(r"RECT \( -?\d+ -?\d+ -?\d+ -?\d+ \)", end),
                "unexpected patch",
            )
            ignored += 1
    return {"pins": pins, "wires": wires, "vias": vias, "unused_rectangles": ignored}


def paths(description):
    adj = defaultdict(set)

    def link(a, b):
        adj[a].add(b)
        adj[b].add(a)

    for via in description["vias"]:
        x, y = via["center"]
        k = via["layer"]
        require(
            via["planes"] == [f"Metal{k}", f"Via{k}", f"Metal{k + 1}"], "invalid via"
        )
        link((k, x, y), (k + 1, x, y))
    for k, x, y, a, b in description["wires"]:
        require((x == a) != (y == b), "non-Manhattan")
        link((k, x, y), (k, a, b))
    for k, x, y, a, b in description["wires"]:
        for level, u, v in list(adj):
            if (
                level == k
                and min(x, a) <= u <= max(x, a)
                and min(y, b) <= v <= max(y, b)
                and (u, v) != (x, y)
            ):
                link((k, x, y), (k, u, v))
    contacts = {}
    for pin, entry in description["pins"].items():
        candidates = [
            (k, x, y)
            for k, x, y in adj
            if k == 1
            and any(a < x < c and b < y < d for a, b, c, d in entry["rectangles"])
        ]
        require(len(candidates) == 1, "no unique contact for " + pin)
        contacts[pin] = candidates[0]
    group = {contacts[SOURCE]: [contacts[SOURCE]]}
    todo = deque(group)
    while todo:
        at = todo.popleft()
        for other in sorted(adj[at]):
            if other not in group:
                group[other] = group[at] + [other]
                todo.append(other)
    require(all(v in group for v in contacts.values()), "geometric break")
    return {pin: list(map(list, group[pos])) for pin, pos in contacts.items()}


def branch(text):
    """Retain every resistor on the affected net, with original identifiers and units."""
    header, *parts = text.split("*D_NET ")
    unit = single(header, r"^\*R_UNIT (.*)$")
    require(unit == "1 OHM", "unit")
    names = dict(re.findall(r"^(\*\d+) (\S+)$", header, re.MULTILINE))

    def rendered(node):
        inst, sep, pin = node.partition(":")
        return net_check.unquote(names[inst]) + sep + pin

    (part,) = [x for x in parts if rendered(x.split(None, 1)[0]) == NET]
    lines = part.split("*RES\n")[1].split("*END\n")[0].splitlines()
    rows = []
    for line in lines:
        number, a, b, r = line.split()
        require(Decimal(r).is_finite() and Decimal(r) >= 0, "resistance")
        rows.append(
            {
                "index": int(number),
                "from": a,
                "to": b,
                "ohm": r,
                "nodes": [rendered(a), rendered(b)],
            }
        )
    return {"scale": unit, "name": part.split(None, 1)[0], "rows": rows}


def resistance(item):
    rows = item["rows"]
    require(
        item["scale"] == "1 OHM"
        and item["name"] == "*85"
        and [row["index"] for row in rows] == list(range(1, 10)),
        "SPEF scale or count",
    )
    isolated = [r for r in rows if {LOST, NET + ":50"}.intersection(r["nodes"])]
    require(
        isolated
        == [
            {
                "index": 9,
                "from": "*233:B",
                "to": "*85:50",
                "ohm": "21.936",
                "nodes": [LOST, NET + ":50"],
            }
        ],
        "unexpected isolated resistance",
    )


def read(download):
    identity = json.loads((DATA / "attempt-run.json").read_bytes())
    key = identity["archive"]
    files = adaptive_check.files(identity["manifest"], key, True)
    if download:
        binding.git("fetch", "--no-tags", binding.URL + ".git", key)
    blob = binding.git("show", key + ":" + RAW)
    require(binding.sha(blob) == files[RAW], "source changed")
    _, d = p.reader.unpack(blob)
    refs = {}
    libraries = {}
    for label in ("stdcell", "tech"):
        name = "lef/sg13cmos5l_" + label + ".lef"
        value = p.flow.PDK / name
        refs[name] = p.hashfile(value)
        require(refs[name] == p.flow.FIVE["files"][name], "wrong LEF")
        libraries[label] = value.read_text()
    design = d["right/routed.def"]
    desc = extract(design, libraries["stdcell"], libraries["tech"])
    spef = d["right/routed.spef"]
    require(
        net_check.def_nets(design)[NET] == net_check.spef_nets(spef)[NET],
        "pin mismatch",
    )
    (split,) = interconnect.graph(spef)["disconnected"]
    require(net_check.unquote(split["net"]) == NET, "wrong net")
    ann = {
        k: p.reader.cleaned(d[f"right/{k}-annotation.rpt"]) for k in ("ff", "tt", "ss")
    }
    result = {
        "schema": "mirror-path-1",
        "units": "nm",
        "archive": key,
        "payload": files[RAW],
        "def_sha256": binding.sha(design.encode()),
        "lef": refs,
        "net": NET,
        "layout": desc,
        "paths": paths(desc),
        "sta": ann,
        "resistance_components": split["components"],
        "resistors": branch(spef),
        "evidence": "routed_model",
    }
    verify(result)
    return result


def verify(result):
    require(
        result["schema"] == "mirror-path-1"
        and result["net"] == NET
        and result["units"] == "nm"
        and result["archive"] == adaptive_check.INITIAL
        and result["payload"]
        == json.loads((DATA / "attempt-run.json").read_bytes())["manifest"]["files"][
            RAW
        ],
        "witness origin",
    )
    route = result["layout"]
    members = sorted(route["pins"])
    require(
        paths(route) == result["paths"] and LOST in members and len(members) == 6,
        "incomplete signal path",
    )
    resistance(result["resistors"])
    comps = result["resistance_components"]
    require(
        len(comps) == 2
        and sorted(a for c in comps for a in c["pins"]) == members
        and {"nodes": 2, "pins": [LOST]} in comps,
        "component mismatch",
    )
    require(
        set(result["sta"]) == {"ff", "tt", "ss"}
        and all(
            lines
            == [
                "Found 2 unannotated drivers.",
                "VDD",
                "VSS",
                "Found 1 partially unannotated drivers.",
                SOURCE.replace(":", "/"),
                LOST.replace(":", "/"),
            ]
            for lines in result["sta"].values()
        ),
        "different STA finding",
    )
    for f, v in result["lef"].items():
        require(p.flow.FIVE["files"][f] == v, "library revision")
    print(
        "Six DEF contacts linked by centerlines and via centers, two SPEF components, STA agrees across three corners"
    )
    print(SOURCE, "to", LOST, result["paths"][LOST])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    opt = cli.parse_args()
    if opt.out or opt.raw or opt.fetch:
        obj = read(opt.fetch)
        if opt.out:
            with opt.out.open("xb") as file:
                file.write(encoded(obj))
        else:
            require(encoded(obj) == (DATA / FILE).read_bytes(), "changed raw geometry")
    else:
        verify(json.loads((DATA / FILE).read_bytes()))
