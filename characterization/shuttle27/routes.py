"""Reconcile all first-level routed vias in the submitted-format DEF and GDS."""

import argparse
import json
import re
from collections import Counter, defaultdict
from struct import unpack

from manufacturing import fourway
from manufacturing.density import stream
from manufacturing.panels import verify_kit
from manufacturing.records import TOP, digest, formatted, require

from . import inputs as i

RESULT = i.HERE / "routes.json"
ALLOWED = {"Via1_YY": 1, "Via1_XY": 1, "via1_2_2100_440_1_5_410_410": 5}
LAYERS = {8: "Metal1", 19: "Via1", 10: "Metal2"}
SLOTS = ("four", "exchange4")


def positions(data):
    text = data.decode()
    require(
        "UNITS DISTANCE MICRONS 1000 ;" in text
        and "DIEAREA ( 0 0 ) ( 202080 154980 ) ;" in text,
        "units or block",
    )
    pat = r"\( (\d+) (\d+) \) ([Vv]ia1_\w+)\b"
    sites = sorted((name, int(x), int(y)) for x, y, name in re.findall(pat, text))
    require(
        len(sites) == len(re.findall(r"\) [Vv]ia1_\w+", text))
        and "Via1_DC2L" not in text
        and "ROWCOL 1 5" in text
        and {x[0] for x in sites} == ALLOWED.keys(),
        "unexpected via style",
    )
    return sites


def placed(gds):
    """Reject an added cut or transform instead of relying on cell-name absence."""
    refs = defaultdict(list)
    shapes = defaultdict(lambda: defaultdict(list))
    for owner, kind, r in stream.elements(gds):
        if kind in (0x0A00, 0x0B00):
            name = r[0x1206].rstrip(b"\x00").decode("ascii")
            if name.startswith("VIA_"):
                require(
                    owner == TOP and kind == 0x0A00 and set(r) == {0x1206, 0x1003},
                    "transformed reference",
                )
                refs[name].append(unpack(">ii", r[0x1003]))
            continue
        layer = int.from_bytes(r.get(0x0D02, b""), "big")
        if layer == 19:
            require(owner.startswith("VIA_"), "unexpected Via1 outside reference")
        if not owner.startswith("VIA_") or layer not in LAYERS:
            continue
        require(
            kind == 0x0800 and int.from_bytes(r[0x0E02], "big") == 0,
            "unknown via drawing",
        )
        shapes[owner][LAYERS[layer]].append(list(stream.polygon(r)))
    sites = []
    drawings = {}
    for name, d in sorted(shapes.items()):
        if "Via1" not in d:
            continue
        key = name[4:]
        require(
            key in ALLOWED
            and len(d["Via1"]) == ALLOWED[key]
            and len(d) == 3
            and len(d["Metal1"]) == len(d["Metal2"]) == 1
            and refs[name],
            "cut count",
        )
        for x, y, u, v in d["Via1"]:
            require(u - x == v - y == 190, "size")
            for layer in ("Metal1", "Metal2"):
                a, b, c, e = d[layer][0]
                require(a <= x < u <= c and b <= y < v <= e, "cut lacks metal")
        sites.extend((key, x, y) for x, y in refs[name])
        drawings[key] = {k: sorted(v) for k, v in d.items()}
    require(drawings.keys() == ALLOWED.keys(), "missing cut cells")
    return sorted(sites), drawings


def prove(def_bytes, gds):
    first = positions(def_bytes)
    second, types = placed(gds)
    require(first == second, "different Via1 instances")
    counts = Counter(name for name, _, _ in first)
    return {
        "def": digest(def_bytes),
        "gds": digest(gds),
        "locations": digest(formatted(first)),
        "instances": len(first),
        "cuts": sum(ALLOWED[k] * v for k, v in counts.items()),
        "counts": dict(sorted(counts.items())),
        "shapes_nm": types,
        "DC2L_references": 0,
    }


def double(layout):
    files = fourway.content(layout)
    runs = verify_kit.restore(files, layout)
    result = []
    for k, group in runs.items():
        manifest = json.loads(files[f"signoff/{k}-manifest.json"])
        require(
            all(digest(v) == manifest["files"][n] for n, v in group.items()),
            "report identity",
        )
        result.append(
            prove(group[f"final/def/{TOP}.def"], group[f"submission/{TOP}.gds"])
        )
    a, b = result
    require((a | {"gds": b["gds"]}) == b, "inconsistent repeats")
    print(layout, a["counts"], a["instances"], a["cuts"], flush=True)
    return a | {"repeat_gds": b["gds"]}


def verify(record=False):
    i.snapshot()
    comparison = i.TECH_RESULT.read_bytes()
    require(
        digest(comparison)
        == "6bd6e3cc95fb61b370930bc8027d3026bb4865c147c3d813d205bdee380da458",
        "different via",
    )
    result = {
        "schema": "sv-via1-usage-1",
        "evidence": "asic_implementation",
        "physical": False,
        "approved": False,
        "comparison": digest(comparison),
        "designs": {k: double(k) for k in SLOTS},
    }
    i.save(RESULT, record, result)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    verify(p.parse_args().record)
