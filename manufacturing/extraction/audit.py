"""Check saved extraction responses and controls, without a process kit or extractor."""

import json
import re
from collections import Counter
from decimal import Decimal

from manufacturing.records import REV, digest, formatted, require

from .probe import HERE, LAYERS, MAGIC, PINS, fixture

FIXTURES = "82e0bd50365408f4cb57e00ac4872a0b8088c8691febd2ff8bc81283a6d6f985"


def saved(stem, pin):
    doc = (HERE / (stem + ".json")).read_bytes()
    obj = json.loads(doc)
    require(formatted(obj) == doc and digest(doc) == pin, "changed " + stem)
    return obj


def metadata(data):
    require(
        data["physical"] is data["authorization"] is False
        and data["technology"] == PINS
        and data["revision"] == REV
        and data["tool"] == MAGIC,
        "wrong scope",
    )


def fixtures(data):
    metadata(data)
    require(
        data["mode"] == "public_magic_pex_fixture"
        and data["plan"] == digest((HERE / "plan.md").read_bytes()),
        "wrong fixture plan",
    )
    expected = {
        str(n) + "-" + kind for n in LAYERS for kind in ("bare", "filler", "drawing")
    }
    results = data["result"]
    require(expected == set(results), "incomplete fixture grid")
    counts = {}
    for n in LAYERS:
        variants = {}
        for kind in ("bare", "filler", "drawing"):
            result = results[str(n) + "-" + kind]
            require(
                result["gds"] == digest(fixture(n, kind))
                and result["diagnostic_messages"] == 2
                and result["mos_count"] == 0,
                "different fixture or log",
            )
            rows = result["sample"]
            network = result["detailed"]
            require(
                network == sorted(network)
                and rows == sorted(rows)
                and digest(formatted(network)) == result["spice_cap_sha256"]
                and digest(formatted(rows)) == result["extraction_sha256"]
                and Counter(x.split()[0] for x in rows) == result["ext_counts"]
                and len(network) == result["capacitors"] > 0,
                "inconsistent capacitor record",
            )
            nodes = {
                r.split()[1].strip('"'): r.split()
                for r in rows
                if r.startswith("node ")
            }
            require(
                len(nodes)
                == result["ext_counts"]["node"]
                == (2 if kind == "bare" else 22)
                and {"LOW", "HIGH"} <= nodes.keys(),
                "fixture nodes",
            )
            for line in network:
                x, y, c, *suffix = line.split()
                require(
                    x != y
                    and {x, y} <= nodes.keys() | {"sub"}
                    and re.fullmatch(r"([0-9]+(\.[0-9]+)?)f", c)
                    and Decimal(c[:-1]) > 0
                    and suffix in ([], [";", "**FLOATING"]),
                    "invalid capacitance entry",
                )
            added = [
                fields for name, fields in nodes.items() if name not in ("LOW", "HIGH")
            ]
            require(
                all(v[6].endswith("fill") == (kind == "filler") for v in added),
                "wrong datatype interpretation",
            )
            if kind == "filler":
                require(
                    all(v[2:4] == ["0", "0"] for v in added), "unexpected node response"
                )
            variants[kind] = network
        bare = variants["bare"]
        drawn = variants["drawing"]
        require(
            variants["filler"] == bare
            and len(bare) == (2 if n == 126 else 3)
            and len(drawn) == len(bare) + 79
            and drawn != bare,
            "capacitor sensitivity changed",
        )
        counts[n] = [len(variants[k]) for k in ("bare", "filler", "drawing")]
    return counts


def main():
    print(
        "Magic fixture counts, bare / filler / drawing",
        fixtures(saved("probe", FIXTURES)),
    )
    print("No post-fill delay or energy evidence. HOLD.")


if __name__ == "__main__":
    main()
