"""Pin every eligible command to the two exact routed macros."""

import argparse
import json
from pathlib import Path

from ..model import digest, dumps, require

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BOOK = HERE / "catalog.json"
KEY = "2ab27772b1a7f7569afc1451b74cb56e6d167c2cf50111a5c6da1013609ac88b"
LAYOUTS = ("mixed", "swapped")
FAMILIES = ("product", "filter")
METHODS = ("prefix", "wallace", "learned", "signed")


def make():
    from asic.mixed import design, transfer
    from asic.orders import population

    test = population.read()
    out = {}
    original = design.population()
    for mode in LAYOUTS:
        source = ROOT / "asic/mixed/records" / mode
        raw = (source / "result.json").read_bytes()
        old = json.loads(raw)
        info = test["summary"]["inputs"][mode]
        require(
            digest(raw) == info["prior"]
            and info["netlist"] == old["release"]["netlist"]
            and info["gds"] == old["release"]["gds_sha256"],
            "stale layout",
        )
        arms = {}

        def register(tag, family, row, panel, selected=None, layout=mode, store=arms):
            lanes = [i for pair in transfer.organize(layout, family) for i in pair]
            u, v, z = row[family]
            launch = row[family + "_launch"]
            bit = row[family + "_bit"]
            require(
                (u ^ v) == 1 << launch and (v ^ z) >> bit & 1 and tag not in store,
                "unexcited bit",
            )
            store[tag] = {
                "methods": list(METHODS[:2] if family == "product" else METHODS[2:]),
                "lanes": lanes,
                "family": family,
                "group": panel,
                "bit": bit,
                "launch": launch,
                "states": [u, v, z],
                "preload": [row["product"][0], row["mask"], row["filter"][0], row["A"]],
                "preintegration": selected,
            }

        for i, case in enumerate(original):
            label = "target" if not i else "draw" + str(i - 1)
            for f in FAMILIES:
                entry = old["study"]["families"][f]["trials"][label]
                require(case == entry["command"], "test input changed")
                register(f + "-" + label, f, case, "transfer", entry["expected"])
        for item in test["cases"]:
            register(
                item["id"],
                item["family"],
                item["command"],
                item["group"],
                item["forecast"]["midpoint"]["lead"],
            )
        out[mode] = {
            "gds": info["gds"],
            "netlist": info["netlist"],
            "registration": population.PIN,
            "original": design.PIN,
            "vectors": arms,
        }
    return out


def read(mode):
    raw = BOOK.read_bytes()
    require(digest(raw) == KEY and mode in LAYOUTS, "incorrect inventory")
    row = json.loads(raw)[mode]
    require(len(row["vectors"]) == 306, "incomplete command set")
    return row


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    a = cli.parse_args()
    data = make()
    body = (dumps(data) + "\n").encode()
    if a.issue:
        require(KEY is None, "sealed catalogue")
        with BOOK.open("xb") as f:
            f.write(body)
    else:
        for layout in LAYOUTS:
            require(data[layout] == read(layout), "changed inventory")
    print("CATALOG", digest(body), len(data["mixed"]["vectors"]))
