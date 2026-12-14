"""Inspect a checksum-bound TT0004 layout and two corresponding top netlists."""

import re
from collections import Counter
from pathlib import Path

from manufacturing.records import digest, formatted, require

BASE = Path(__file__).resolve().parent
BUILD = BASE.parents[1] / "build/carrier"
GDS = "gds/TT0004.oas"
NET = "netlist/tt_ihp_wrapper.nl.v"
PNL = "netlist/tt_ihp_wrapper.v"
FILES = {
    GDS: "c102e52ab4de3df230e481dfa856f318d86492ece29ee186d6489e7928ca92de",
    NET: "26e242a05a83a44d3ef10e018d75adaf01153adc2ce98337282696caa2197379",
    PNL: "0491dc0f520246a52fc3903b097c8cb517337f60f84fb005366927bad6337fc2",
}
REV = "66fb0eb377f4e565a6f7b275ad748bc21783f57a"


def top(folder):
    require(
        all(digest((folder / k).read_bytes()) == v for k, v in FILES.items()),
        "different carrier release",
    )
    results = []
    for key in (NET, PNL):
        body = (folder / key).read_text()
        instances = re.findall(
            r"(?m)^ +(\w+) +\\?(\S+) +\((.*?)\);", body, flags=re.DOTALL
        )
        mux = [
            int(re.fullmatch(r"top_I\.branch\[(\d+)\].check_mask.mux_I", k)[1])
            for kind, k, w in instances
            if kind == "tt_mux"
        ]
        (ctrl,) = [w for kind, k, w in instances if kind == "tt_ctrl"]
        (clk,) = [
            w
            for kind, k, w in instances
            if kind == "sg13cmos5l_IOPadIn" and k.startswith("gpio[49].")
        ]
        require(
            ".pad(pad_raw[49])" in clk
            and r"\gpio[49].gpio_I.pad_in " in clk
            and r"\gpio[49].gpio_I.pad_in " in ctrl,
            "clock pad",
        )
        results.append(
            {
                "branches": sorted(mux),
                "projects": sum(int(k.startswith("tt_um_")) for k, _, _ in instances),
            }
        )
    require(
        results[0] == results[1] and results[0]["branches"] and results[0]["projects"],
        "different netlists",
    )
    return results[0]


def inventory(path):
    from klayout import db

    require(db.__version__ == "0.30.14", "reader version")
    ly = db.Layout()
    ly.read(str(path))
    data = {}
    (top,) = ly.top_cells()
    for cell in ly.each_cell():
        if not (
            cell == top
            or cell.name.startswith(
                ("tt_ihp_wrapper", "tt_ctrl", "tt_mux", "sg13cmos5l_IOPadIn")
            )
        ):
            continue
        layers = {}
        texts = {}
        for i in ly.layer_indexes():
            sh = cell.shapes(i)
            if sh.is_empty():
                continue
            layer = ly.get_info(i).to_s()
            layers[layer] = sh.size()
            words = [s.text.string for s in sh.each() if s.is_text()]
            if words:
                texts[layer] = sorted(words)
        children = Counter()
        for item in cell.each_inst():
            children[item.cell.name] += sum(1 for t in item.cell_inst.each_trans())
        d = {
            "bbox": cell.bbox().to_s(),
            "layers": layers,
            "text": texts,
            "children": dict(children),
        }
        print(
            cell.name,
            d["bbox"],
            len(children),
            sum(children.values()),
            len(layers),
            [(k, len(t), t[:2]) for k, t in texts.items()][:9],
            flush=True,
        )
        data[cell.name] = d
    return {"dbu": ly.dbu, "top": top.name, "cells": ly.cells(), "blocks": data}


def run():
    folder = BUILD / "public/release/v.1.0.0"
    net = top(folder)
    print(net, flush=True)
    report = {
        "schema": "sv-historical-carrier-1",
        "evidence": "external_layout",
        "approved": False,
        "device_tested": False,
        "inputs": FILES,
        "revision": REV,
        "netlist": net,
        "layout": inventory(folder / GDS),
    }
    out = BUILD / "reports"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "outline.json").open("xb") as f:
        f.write(formatted(report))


if __name__ == "__main__":
    run()
