"""Independently compare geometry, netlist and provenance of the archived shuttle build."""

import argparse
from collections import Counter
import json
import re
from xml.etree import ElementTree as ET
from pathlib import Path

import klayout.db as db
from library import ROOT, HERE
from shuttle import SHUTTLE, TOP, FILES, validate
from guard import strict

METRICS = (
    "route__drc_errors",
    "magic__drc_error__count",
    "design__lvs_device_difference__count",
    "design__lvs_net_difference__count",
    "design__lvs_property_fail__count",
    "design__lvs_error__count",
    "design__lvs_unmatched_device__count",
    "design__lvs_unmatched_net__count",
    "design__lvs_unmatched_pin__count",
)


def read(name):
    layout = db.Layout()
    layout.read(str(name))
    if (
        layout.dbu != 0.001
        or layout.top_cell().name != TOP
        or layout.top_cell().bbox() != db.Box(0, 0, 202080, 313740)
    ):
        raise ValueError("unexpected bounds, top or scale")
    return layout


def references(cell):
    return Counter(
        (inst.cell.name, str(t))
        for inst in cell.each_inst()
        for t in inst.cell_inst.each_cplx_trans()
    )


def shapes(cell, index):
    region = db.Region()
    labels = Counter()
    for s in cell.shapes(index).each():
        if s.is_text():
            labels[(s.text.string, str(s.text.trans))] += 1
        elif s.is_box() or s.is_path() or s.is_polygon() or s.is_simple_polygon():
            region.insert(s.polygon)
        else:
            raise ValueError("unrecognized shape class")
    return region, labels


def compare(gds, oas):
    def layers(layout):
        return {(v.layer, v.datatype): layout.layer(v) for v in layout.layer_infos()}

    a, b = layers(gds), layers(oas)
    cells = {c.name for c in gds.each_cell()}
    if set(a) != set(b) or cells != {c.name for c in oas.each_cell()}:
        raise ValueError("stream inventories differ")
    areas = Counter()
    labels = 0
    for name in sorted(cells):
        left, right = gds.cell(name), oas.cell(name)
        if references(left) != references(right):
            raise ValueError("instance transform disagreement in " + name)
        for layer in sorted(a):
            p, lp = shapes(left, a[layer])
            q, lq = shapes(right, b[layer])
            if lp != lq:
                raise ValueError(f"label mismatch in {name} {layer}")
            labels += sum(lp.values())
            if not (p ^ q).is_empty():
                raise ValueError(f"nonempty polygon XOR in {name} {layer}")
            areas[str(layer)] += p.merged().area()
    if (
        not labels
        or not all(n >= 0 for n in areas.values())
        or max(areas.values()) == 0
    ):
        raise ValueError("no physical data")
    return dict(
        cells=len(cells),
        layers=len(a),
        checked_cell_layers=len(cells) * len(a),
        top_instances=sum(references(gds.top_cell()).values()),
        distinct_cell_label_occurrences=labels,
        mismatches=0,
    )


def screen(path):
    metrics = strict((path / "final/metrics.json").read_text())
    for key in METRICS:
        if type(metrics.get(key)) not in (int, float) or metrics[key] != 0:
            raise ValueError("missing or nonzero metric " + key)
    xml = ET.parse(path / "precheck/results.xml")
    results = xml.findall(".//testcase")
    checks = [r.get("name") for r in results]
    if (
        len(set(checks)) != 10
        or len(checks) != 10
        or any(len(r) for r in results)
        or "KLayout SG13CMOS5L DRC" not in checks
    ):
        raise ValueError("incomplete or failing precheck")
    for f in ("drc_sg13cmos5l.xml", "drc_pin_label.xml", "drc_zero_area.xml"):
        tree = ET.parse(path / "precheck" / f)
        if (
            tree.getroot().tag != "report-database"
            or tree.find("items") is None
            or tree.findall(".//item")
        ):
            raise ValueError("invalid or nonempty database " + f)
    result = {k: metrics[k] for k in METRICS}
    for key in (
        "timing__setup__ws",
        "timing__hold__ws",
        "route__wirelength",
        "design__die__area",
        "design__instance__area__stdcell",
    ):
        v = metrics[key]
        if type(v) not in (float, int) or not 0 <= v < 1e9:
            raise ValueError("missing or negative metric " + key)
        result[key] = v
    result["precheck"] = checks
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    regs = validate()
    report = screen(SHUTTLE)
    gds, oas = [
        read(SHUTTLE / "submission" / (TOP + suffix)) for suffix in (".gds", ".oas")
    ]
    data = dict(
        domain="archived_tiny_tapeout_precheck",
        hardware=False,
        authorized_for_submission=False,
        registers=len(regs),
        metrics=report,
        encoding_check=compare(gds, oas),
        sha256={
            ext: FILES["submission/" + TOP + ext]
            for ext in (".gds", ".oas", ".v", ".nom.spef")
        },
    )
    print(json.dumps(data, indent=2))
    path = HERE / "results/streams.json"
    if args.write:
        path.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    elif strict(path.read_text()) != data:
        raise ValueError("published readback differs")


if __name__ == "__main__":
    main()
