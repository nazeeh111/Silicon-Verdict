"""Recover metal connectivity and clock geometry from the historical OASIS."""

import itertools
from collections import defaultdict

from manufacturing.records import digest, formatted, require

from . import inspect as src

LAYERS = (8, 19, 10, 29, 30, 49, 50)
METAL = LAYERS[::2]


def extract(db, ly, cell, observe=None):
    top = cell.name == "TT0004"
    print("Begin", cell.name, flush=True)
    extract = db.LayoutToNetlist(cell.name, ly.dbu)
    cache = {}

    def layer(n, t=0):
        if (n, t) not in cache:
            cache[n, t] = ly.layer(n, t)
        return cache[n, t]

    shapes = {}
    spots = []

    def labels(target, label, tr):
        for n in METAL:
            for s in target.shapes(layer(n, 25)).each():
                if not s.is_text():
                    continue
                text = s.text.string
                if text in (
                    "VGND",
                    "VPWR",
                    "VSS",
                    "VDD",
                    "iovdd",
                    "iovss",
                    "vdd",
                    "vss",
                ):
                    continue
                if top:
                    if target.name.startswith("tt_um_") and text != "clk":
                        continue
                    if target.name in ("tt_ctrl", "tt_mux") and not (
                        text.startswith(("spine_", "pad_ui_in[", "um_iw["))
                    ):
                        continue
                    if target.name == "sg13cmos5l_IOPadIn" and text != "p2c":
                        continue
                pos = tr * db.Point(s.text.trans.disp)
                spots.append([label + "/" + text, n, pos.x, pos.y])

    if not top:
        labels(cell, "TOP", db.Trans())
    instances = {}
    for n in LAYERS:
        if top:
            shapes[n] = db.Region(cell.shapes(layer(n)))
        else:
            shapes[n] = db.Region(cell.begin_shapes_rec(layer(n)))
    for inst in cell.each_inst():
        kid = inst.cell
        kind = kid.name
        if top:
            if kind.startswith("VIA_"):
                for n in LAYERS:
                    r = db.Region(kid.begin_shapes_rec(layer(n)))
                    if not r.is_empty():
                        for tr in inst.cell_inst.each_trans():
                            shapes[n].insert(r.transformed(tr))
                continue
            if kind not in (
                "tt_ctrl",
                "tt_mux",
                "sg13cmos5l_IOPadIn",
            ) and not kind.startswith("tt_um_"):
                continue
        elif (
            not kind.startswith("sg13cmos5l_") or "_fill_" in kind or "_decap_" in kind
        ):
            continue
        for tr in inst.cell_inst.each_trans():
            label = f"{kind}@{tr.to_s()}"
            require(label not in instances, "same transformed instance " + label)
            instances[label] = tr.to_s()
            if top:
                for n in METAL:
                    r = db.Region(kid.shapes(layer(n, 2)))
                    if not r.is_empty():
                        shapes[n].insert(r.transformed(tr))
            labels(kid, label, tr)
    # Explicitly connect drawings on a layer, then connect each drawing to
    # its immediately adjacent via cut. The flat extractor has no named nets.
    for n, r in shapes.items():
        r.merge()
        extract.register(r, "L" + str(n))
        extract.connect(r)
    for a, b in itertools.pairwise(LAYERS):
        extract.connect(shapes[a], shapes[b])
    extract.extract_netlist()
    print(
        "Shapes",
        {n: r.size() for n, r in shapes.items()},
        "probes",
        len(spots),
        flush=True,
    )
    observed = defaultdict(list)
    missing = []
    nets = {}
    for label, n, x, y in sorted(spots):
        net = extract.probe_net(shapes[n], db.Point(x, y))
        if net is None:
            missing.append([label, n, x, y])
            continue
        key = net.cluster_id
        nets[key] = net
        observed[key].append([label, n, x, y])
    print("Observed", len(nets), "missing", len(missing), missing[:4], flush=True)
    details = []
    for net, pts in sorted(observed.items(), key=lambda group: group[1]):
        # Preserve the full set of observed crossing terminals for independent
        # cone selection. No sorting on a coordinate or connection outcome.
        metrics = {}
        for n, r in shapes.items():
            g = extract.shapes_of_net(nets[net], r)
            if not g.is_empty():
                metrics[str(n)] = [g.area(), g.perimeter(), g.size()]
                if observe is not None:
                    observe(len(details), pts, n, g)
        details.append({"probes": pts, "layers": metrics})
    return {"instances": instances, "connections": details, "unresolved": missing}


def run():
    from klayout import db

    root = src.BUILD / "public/release/v.1.0.0"
    src.top(root)
    ly = db.Layout()
    ly.read(str(root / src.GDS))
    require(ly.dbu == 0.001 and db.__version__ == "0.30.14", "layout units or reader")
    folder = src.BUILD / "reports"
    require(
        (folder / "outline.json").read_bytes()
        == (src.BASE / "records/outline.json").read_bytes(),
        "changed inventory",
    )
    for name in ["tt_ctrl", "tt_mux", "TT0004"]:
        info = extract(db, ly, ly.cell(name))
        info.update(
            approved=False,
            evidence="historical_routing",
            physical=False,
            section=name,
            source=src.FILES[src.GDS],
            plan=digest((src.BASE / "metal.md").read_bytes()),
        )
        for r in info["connections"]:
            if any(
                t[0].endswith(
                    ("/spine_iw[11]", "/spine_top_iw[11]", "/pad_ui_in[0]", "/um_iw[0]")
                )
                for t in r["probes"]
            ):
                print(
                    "Clock points",
                    len(r["probes"]),
                    r["probes"][:6],
                    r["layers"],
                    flush=True,
                )
        with (folder / (name + ".json")).open("xb") as f:
            f.write(formatted(info))


if __name__ == "__main__":
    run()
