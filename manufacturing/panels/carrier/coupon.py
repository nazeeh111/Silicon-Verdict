"""Run only the archived 27a metal steps on isolated, framed macro copies."""

import argparse
import subprocess
import sys

from manufacturing.panels import bounds
from manufacturing.records import digest, formatted, require

from . import inputs as i

HALO = 8000
W, H = i.W, i.H
POSITIVE = (500000, 500000, 550000, 550000)
NEGATIVE = (500000, 650000, 550000, 700000)
LAYERS = (8, 10, 30, 50)
NAME = "SV_METAL_EXPERIMENT"
HOME = i.WORK / "coupon"
FILES = ("source.gds", "standard.gds", "boost.gds")


def rect(site):
    x, y, _ = site
    return (x - HALO, y - HALO, x + W + HALO, y + H + HALO)


def local(box, site):
    x, y, orientation = site
    a, b, u, v = box
    a, b, u, v = a - x, b - y, u - x, v - y
    if orientation in ("FN", "S"):
        a, u = W - u, W - a
    if orientation in ("FS", "S"):
        b, v = H - v, H - b
    return a, b, u, v


def place(box, site):
    x, y, o = site
    a, b, u, v = local(box, (0, 0, o))
    return a + x, b + y, u + x, v + y


def contains(inner, outer):
    a, b, u, v = inner
    l, t, r, q = outer
    return l <= a < u <= r and t <= b < v <= q


def regions():
    return {
        **{f"{m}/{b}": rect(i.site(m, b)) for m, b in i.SAMPLES},
        "empty": POSITIVE,
        "excluded": NEGATIVE,
    }


def ring(box):
    x, y, u, v = box
    return [
        (x - 1000, y - 1000, u + 1000, y),
        (x - 1000, v, u + 1000, v + 1000),
        (x - 1000, y, x, v),
        (u, y, u + 1000, v),
    ]


def construct(mode, fetch, sites):
    from klayout import db

    raw = bounds.package(mode, fetch)[0][bounds.GDS]
    require(digest(raw) == i.GDS[mode], "input GDS changed")
    file = HOME / "original.gds"
    file.write_bytes(raw)
    ly = db.Layout()
    ly.read(str(file))
    child = ly.top_cell()
    require(ly.dbu == 0.001 and child.bbox() == db.Box(0, 0, W, H), "macro extent")
    for layer in [(39, 0), (160, 0), *((l, 22) for l in LAYERS)]:
        require(
            db.Region(child.begin_shapes_rec(ly.layer(*layer))).is_empty(),
            "unexpected filler or seal in source",
        )
    top = ly.create_cell(NAME)
    transform = {
        "N": db.Trans.R0,
        "FN": db.Trans.M90,
        "FS": db.Trans.M0,
        "S": db.Trans.R180,
    }
    for m, b in i.SAMPLES:
        x, y, o = sites[f"{m}/{b}"]
        t = db.Trans(
            transform[o],
            x + (W if o in ("FN", "S") else 0),
            y + (H if o in ("FS", "S") else 0),
        )
        require(t * child.bbox() == db.Box(x, y, x + W, y + H), "position")
        top.insert(db.CellInstArray(child.cell_index(), t))
    for r in regions().values():
        for box in ring(r):
            top.shapes(ly.layer(39, 0)).insert(db.Box(*box))
    top.shapes(ly.layer(160, 0)).insert(db.Box(*NEGATIVE))
    ly.write(str(HOME / FILES[0]))


def klayout(tag, cmd):
    dst = i.REPORTS / (tag + ".log")
    # The pinned Ubuntu binary embeds the system Python. Do not give it
    # actions/setup-python's libpython or the pip database reader.
    env = {
        "HOME": str(HOME),
        "LANG": "C.UTF-8",
        "PATH": "/usr/bin:/bin",
        "PYTHONDONTWRITEBYTECODE": "1",
        "KLAYOUT_PYTHONPATH": "/usr/lib/python3.12:/usr/lib/python3.12/lib-dynload:/usr/lib/python3/dist-packages",
        "PDK_ROOT": str(i.SRC / "pdk"),
        "PDK": i.TECH,
        "KLAYOUT_HOME": str(HOME / "prefs"),
    }
    with dst.open("xb") as out:
        status = subprocess.run(
            ["klayout", "-b", "-zz", *map(str, cmd)],
            cwd=HOME,
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
            timeout=1200,
            check=False,
        )
    log = dst.read_text(errors="replace")
    print(log[-1500:], flush=True)
    require(
        status.returncode == 0 and "ERROR:" not in log, tag + " failed " + log[-480:]
    )


def inspect(name):
    from klayout import db

    ly = db.Layout()
    ly.read(str(HOME / name))
    top = ly.top_cell()
    require(ly.dbu == 0.001 and top.name == NAME, "unexpected stream")

    def shapes(layer, purpose):
        return db.Region(top.begin_shapes_rec(ly.layer(layer, purpose)))

    wires = {}
    items = {}
    for layer in LAYERS:
        material = shapes(layer, 0).merged()
        by_key = {}
        for key, window in regions().items():
            by_key[key] = (material & db.Region(db.Box(*window))).area()
        wires[str(layer)] = by_key
        boxes = []
        for poly in shapes(layer, 22).each():
            box = poly.bbox()
            require(poly.is_box() and box.area() > 0, "nonrectangular filler")
            boxes.append((box.left, box.bottom, box.right, box.top))
        items[str(layer)] = sorted(boxes)
    return {"wires": wires, "fill": items}


def run(mode, fetch):
    from klayout import db

    i.REPORTS.mkdir(exist_ok=False, parents=True)
    HOME.mkdir(exist_ok=False)
    script = i.PDK / "scripts/filler.py"
    i.sources(fetch)
    sites = i.native(fetch)
    construct(mode, fetch, sites)
    version = subprocess.check_output(["klayout", "-b", "-v"], text=True).strip()
    require("0.30.14" in version, "KLayout version")
    print(
        "Database reader",
        getattr(db, "__version__", "0.30.14"),
        "command",
        version,
        flush=True,
    )
    (HOME / "interpreter.py").write_text(
        "import math, pathlib, pya, sys\n"
        "print(sys.version, math.isqrt(176399), getattr(math, '__file__','built-in'), flush=True)\n"
    )
    klayout("interpreter", ["-r", "interpreter.py"])
    klayout(
        "standard",
        [
            "-r",
            script,
            "-rd",
            "output_file=" + FILES[1],
            "-rd",
            "no_activ",
            "-rd",
            "no_topmetal",
            FILES[0],
        ],
    )
    klayout("boost", ["-r", i.BOOST, "-rd", "output_file=" + FILES[2], FILES[1]])
    original, first, second = map(inspect, FILES)
    require(
        original["wires"] == first["wires"] == second["wires"]
        and not any(original["fill"].values()),
        "drawing area changed",
    )
    diff = {}
    for layer, rects in second["fill"].items():
        base = set(first["fill"][layer])
        require(
            len(base) == len(first["fill"][layer])
            and len(rects) == len(set(rects))
            and base <= set(rects),
            "missing or repeated island",
        )
        diff[layer] = sorted(set(rects) - base)
        require(not diff[layer] or layer == "10", "boost on unexpected layer")
    require(diff["10"], "boost produced no change")
    summary = {
        "schema": "sv-carrier-fill-coupon-1",
        "assignment": mode,
        "physical": False,
        "approved": False,
        "integrated": False,
        "source": i.PIN,
        "gds": i.GDS[mode],
        "sites": digest(formatted(sites)),
        "version": version,
        "windows": regions(),
        "wires": original["wires"],
        "standard": first["fill"],
        "additional": diff["10"],
    }
    report = formatted(summary)
    (i.REPORTS / "coupon.json").write_bytes(report)
    print(
        "::notice title=Carrier diagnostic::",
        mode,
        len(first["fill"]["10"]),
        len(diff["10"]),
        digest(report),
        flush=True,
    )


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("mode", choices=i.MODES)
    arg.add_argument("--fetch", action="store_true")
    a = arg.parse_args()
    try:
        run(a.mode, a.fetch)
    except Exception as exc:
        print(
            "::error title=Metal fill::"
            + str(exc)
            .replace("%", "%25")
            .replace("\n", "%0A")
            .replace("\r", "%0D")[:700],
            file=sys.stderr,
        )
        raise
