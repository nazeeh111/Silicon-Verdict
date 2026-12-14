"""Recover only metal and vias on the clock paths selected from probe connectivity."""

from asic.accumulator.study import pack
from manufacturing.records import digest, formatted, require

from . import inspect as src
from . import metal, trace

PAD = "sg13cmos5l_IOPadIn"


def contours(region):
    def ring(iterator):
        return [[p.x, p.y] for p in iterator]

    return [
        [
            ring(p.each_point_hull()),
            *[ring(p.each_point_hole(i)) for i in range(p.holes())],
        ]
        for p in region.each()
    ]


def run():
    from klayout import db

    folder = src.BUILD / "reports"
    root = src.BUILD / "public/release/v.1.0.0"
    src.top(root)
    layout = db.Layout()
    layout.read(str(root / src.GDS))
    require(db.__version__ == "0.30.14" and layout.dbu == 0.001, "reader or units")
    verified = trace.recovery()
    design = trace.label_groups(verified)
    polygons = {}
    pad = {}
    for name in trace.SECTIONS + [PAD]:
        selected = design["components"].get(name, {})
        ids = {v: k for k, v in selected.items()}

        def inspect(idx, pts, n, g, ids=ids, name=name):
            if name == PAD and any(k[0] == "TOP/p2c" for k in pts):
                label = "pad_core" + str(idx)
            elif idx in ids:
                label = ids[idx]
            else:
                return
            polygons.setdefault(label, {})[str(n)] = contours(g)

        result = metal.extract(db, layout, layout.cell(name), observe=inspect)
        if name == PAD:
            pad = result
            print("Input pad", pad["connections"][:2], flush=True)
        else:
            for k in ("instances", "connections", "unresolved"):
                require(
                    formatted(result[k]) == formatted(verified[name][k]),
                    "connection changed " + name + " " + k,
                )
            require(set(selected) <= polygons.keys(), "missing selected geometry")
        print("Selected", name, len(polygons), flush=True)
    item = {
        "schema": "sv-historical-clock-metal-1",
        "source": src.FILES[src.GDS],
        "evidence": "external_layout",
        "physical": False,
        "approved": False,
        "probes": design,
        "pad": pad,
        "coordinates_nm": pack(polygons),
    }
    with (folder / "route.json").open("xb") as out:
        out.write(formatted(item))
    print(len(polygons), digest(formatted(polygons)), flush=True)


if __name__ == "__main__":
    run()
