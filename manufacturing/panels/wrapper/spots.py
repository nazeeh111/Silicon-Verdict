"""Recover selected windows directly and evaluate local changes in memory.

No layout is written other than an exact copy of the public input. The
coordinate output contains arithmetic counts and original input digests.
"""

import argparse
import json
import sys
from itertools import combinations

from manufacturing.panels.carrier import cap
from manufacturing.panels.carrier import inputs as ref
from manufacturing.panels.corners import audit as corners
from manufacturing.records import digest, formatted, require

from . import enclose, observe, sweep
from . import inputs as src
from . import recount as rc

HALO = 5000
SCOPE = "local.md"


def witness(data, key):
    e = data["extrema"]
    rects = {}
    for name in ("grid_min", "grid_max", "interior", "exterior"):
        _, x, y = e[name]
        shift = 1 if name == "interior" else 0
        side = 81 if name == "exterior" else 80
        rects[name] = [
            (x + shift) * 10000,
            (y + shift) * 10000,
            (x + side) * 10000,
            (y + side) * 10000,
        ]
    return rects[key]


def candidates(db):
    corners.ledger()
    result = {}
    for mode in ref.MODES:
        wires = cap.wires(mode)
        body = db.Region()
        for r in wires:
            body.insert(db.Box(*r))
        body = body.merged()
        require(body.area() == cap.union(wires), "wire area")
        shapes = {"original": [], "margin420": corners.boxes(mode + "-3")}
        if mode == "four":
            shapes["margin325"] = corners.boxes("rim-325")
        for label, extra in shapes.items():
            fill = db.Region()
            for r in extra:
                fill.insert(db.Box(*r))
            expected = (
                corners.validate(extra, wires, 325 if label == "margin325" else 420)
                if extra
                else 0
            )
            require(
                (body & fill).is_empty() and fill.area() == expected, "filler geometry"
            )
            result[mode + "/" + label] = (body, fill)
    return result


def locations(old):
    by_bounds = {tuple(q): k for k, (q, _) in old["coordinates"].items()}
    out = {
        by_bounds[tuple(q)]: (q, v)
        for q, v in old["macros"]
        if by_bounds[tuple(q)] not in ("0/0", "0/1")
    }
    require(len(out) == 35, "wrong number of one-tile slots")
    gap = min(
        max(a[0] - b[2], a[1] - b[3], b[0] - a[2], b[1] - a[3])
        for (a, _), (b, _) in combinations(out.values(), 2)
    )
    require(gap == 15360 and gap > 2 * HALO, "overlapping influence regions")
    return out


def replacement(db, ly, top, slot, q, inst, values, designs):
    m, b = map(int, slot.split("/"))
    x, y, orient = ref.site(m, b)
    tile = db.Box(*q)
    td = db.Region(tile)
    halo = [x - HALO, y - HALO, x + ref.W + HALO, y + ref.H + HALO]
    hbox = db.Box(*halo)
    band = db.Region(hbox)
    trans = inst.trans
    rot = {"N": db.Trans.R0, "S": db.Trans.R180, "FS": db.Trans.M0, "FN": db.Trans.M90}
    intended = db.Trans(
        rot[orient],
        x + (ref.W if orient in ("S", "FN") else 0),
        y + (ref.H if orient in ("S", "FS") else 0),
    )
    require(
        trans == intended and inst.cell.bbox() == db.Box(0, 0, ref.W, ref.H),
        "position or orientation " + slot,
    )

    def visit(purpose, omit=False):
        it = top.begin_shapes_rec_overlapping(ly.layer(10, purpose), hbox)
        if omit:
            it.unselect_cells([inst.cell.cell_index()])
        return (db.Region(it) & band).merged()

    def own(purpose):
        return (
            db.Region(inst.cell.begin_shapes_rec(ly.layer(10, purpose)))
            .transformed(trans)
            .merged()
        )

    wire = visit(0)
    fixed = visit(0, True)
    drawing = own(0)
    fill = visit(22)
    require(
        visit(24).is_empty() and own(22).is_empty(),
        "unexpected slitting or internal filler " + slot,
    )
    require(
        (drawing - td).is_empty() and (wire ^ (drawing + fixed)).is_empty(),
        "owner reconstruction " + slot,
    )
    old = (wire + fill).merged()
    require((old & td).area() == values[-1], "slot subtotal " + slot)
    removed = db.Region(
        top.begin_shapes_rec_touching(ly.layer(10, 22), tile.enlarged(420, 420))
    ).merged()
    require(
        (removed - band).is_empty() and (removed - fill).is_empty(),
        "fill outside observation " + slot,
    )
    keep = (fill - removed).merged()
    require((keep & td.sized(420)).is_empty(), "unremoved fill " + slot)
    background = (fixed + keep).merged()
    charges = {}
    inner, _ = enclose.extract(db, ly, top, q, charges)
    upper = inner.area() + (sum(v[1] for v in charges.values()) + 1) // 2
    require(inner.area() <= values[-1] <= upper, "old upper support " + slot)
    out = {
        "site": q,
        "orientation": orient,
        "before_nm2": values[-1],
        "orthogonal_nm2": inner.area(),
        "before_upper_nm2": upper,
        "own_drawing_nm2": drawing.area(),
        "fixed_inside_nm2": (fixed & td).area(),
        "fill_removed_nm2": removed.area(),
        "fill_outside_nm2": (removed - td).area(),
        "candidates": {},
    }
    for label, (bare, islands) in designs.items():
        w = bare.transformed(trans)
        f = islands.transformed(trans)
        new = (w + f).merged()
        require(
            (new - td).is_empty() and new.area() == bare.area() + islands.area(),
            "transformed area " + slot,
        )
        after = (background + new).merged()
        minus, plus = old - after, after - old
        difference = old ^ after
        require(
            (difference - band).is_empty()
            and abs(minus.area() + plus.area() - difference.area()) <= 1,
            "symmetric difference " + slot,
        )
        out["candidates"][label] = {
            "insert_nm2": new.area(),
            "after_nm2": (after & td).area(),
            "removed_nm2": minus.area(),
            "added_nm2": plus.area(),
            "change_nm2": difference.area(),
            "outside_nm2": (difference - td).area(),
            "nonrectangular": difference.non_rectilinear().count(),
            "wire_overlap_nm2": (w & fixed).area(),
            "wire_contact": not (w.sized(1) & fixed).is_empty(),
            "fill_blocked": not (f.sized(420) & background).is_empty(),
            "fill_on_wire": not (keep & w.sized(420)).is_empty(),
        }
    return out


def survey(role, ly, top, db):
    output = {}
    if role == "27a":
        enclose.control(db)
        old = rc.catalog(role)
        matches = locations(old)
        slots = {tuple(p): k for k, (p, _) in matches.items()}
        designs = candidates(db)
        for inst in top.each_inst():
            if not inst.cell.name.startswith("tt_um_"):
                continue
            key = slots.get(tuple(observe.box(inst.bbox())))
            if key is None:
                continue
            require(key not in output, "overlapping user instances")
            q, v = matches[key]
            print("Checking", key, flush=True)
            output[key] = replacement(db, ly, top, key, q, inst, v, designs)
        require(set(output) == set(matches), "incomplete placement census")
    return output


def collect(role):
    from klayout import db

    raw, source = src.load(role)
    require(source == rc.source(role), "different layout")
    name = src.WORK / (role + "-check.oas")
    src.cache(name, raw)
    ly = db.Layout()
    ly.read(str(name))
    top = ly.top_cell()
    require(ly.dbu == 0.001 and top.name == rc.catalog(role)["top"], "different cell")
    answers = json.loads(sweep.OUT.read_bytes())
    data = (
        answers["original"][role]["analysis"]
        if role == "26b"
        else answers["separate_27a"]
    )
    samples = {}
    for key in ("grid_min", "grid_max", "interior", "exterior"):
        box = witness(data, key)
        values = observe.shapes(ly, top, db, box)
        charges = {}
        regular, _ = enclose.extract(db, ly, top, box, charges)
        require(regular.area() == data["extrema"][key][0], "unmatched rectilinear area")
        samples[key] = {
            "box": box,
            "values": values,
            "regular": regular.area(),
            "count": len(charges),
            "omitted_area2": sum(rec[1] for rec in charges.values()),
        }
        print("::notice title=Direct window::", role, key, samples[key], flush=True)
    scores = survey(role, ly, top, db)
    return {
        "schema": "sv-direct-mask-1",
        "role": role,
        "source": source,
        "plan": digest((src.HOME / SCOPE).read_bytes()),
        "decision": digest(sweep.OUT.read_bytes()),
        "physical": False,
        "approved": False,
        "project_present": False,
        "integrated": False,
        "windows": samples,
        "slots": scores,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=src.OPTIONS)
    args = parser.parse_args()
    try:
        data = formatted(collect(args.role))
        src.OUT.mkdir(exist_ok=True, parents=True)
        src.cache(src.OUT / (args.role + "-direct.json"), data)
        print("::notice title=Recounts::", len(data), digest(data))
    except Exception as err:
        print(
            "::error title=Direct area check::" + str(err).replace("\n", " ")[:260],
            file=sys.stderr,
        )
        raise
