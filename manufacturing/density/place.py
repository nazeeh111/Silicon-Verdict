"""Try actual fill rectangles in ephemeral diagnostic copies, never a delivery archive."""

import argparse
import json
import subprocess
from pathlib import Path
from struct import pack, unpack_from

from manufacturing.devices import drc, run
from manufacturing.devices import schematic as sc
from manufacturing.devices.sources import GDS, PNL, binding, original
from manufacturing.records import TOP, digest, formatted, require, tree, verify

from . import local, refine
from .audit import audit
from .compute import HERE, NAMES, ROOT, TARGET, scope

BASE = ROOT / "build/fill-diagnostic"
LEVELS = {"M2": 10, "M3": 30, "M4": 50, "TM1": 126}
VIEWS = {
    "combined": (1000, 5000, 5, 420, 420),
    "strict": (2000, 5000, 25, 425, 600),
    "manual": (1000, 5000, 25, 425, 425),
    "top": (5000, 10000, 25, 3050, 3050),
}


def square_area(box):
    a, b, c, d = box
    return (c - a) * (d - b)


def compile_placer(path):
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O3",
            "-Wall",
            "-Wextra",
            "-Werror",
            str(HERE / "place.cpp"),
            "-o",
            str(path),
        ],
        check=True,
    )


def trial(exe, box, rect, metal, view, swap):
    spec = VIEWS[view]
    text = "".join(
        " ".join(map(str, values)) + "\n"
        for values in [(box.right, box.top, len(rect)), (*spec, 100, swap), *rect]
    )
    lines = subprocess.check_output(
        [exe], input=text, text=True, timeout=480
    ).splitlines()
    total, count = map(int, lines[0].split())
    result = [tuple(map(int, line.split())) for line in lines[1:]]
    require(
        len(result) == count and sum(map(square_area, result)) + metal == total,
        "placement totals",
    )
    return total, result


def balance(shapes, target):
    """Allocate by running cumulative area, retaining spatial distribution along a scan."""
    total = sum(map(square_area, shapes))
    if target >= total:
        return shapes
    result = []
    cumulative = 0
    chosen = 0
    for r in shapes:
        cumulative += square_area(r)
        if chosen * total < target * cumulative:
            result.append(r)
            chosen += square_area(r)
    require(chosen >= target, "unfilled target")
    return result


def place(exe, layout, name, prior, fine=None, solver=None):
    from klayout import db

    top = layout.top_cell()
    domain = top.bbox()
    conductor = db.Region(top.begin_shapes_rec(layout.layer(LEVELS[name], 0))).merged()
    metal = conductor.area()
    area = domain.area()
    require(metal == prior["metals_nm2"][name], "different original metal")
    rect = []
    split = conductor.decompose_trapezoids_to_region()
    for poly in split.each():
        require(poly.is_box(), "non-rectangular decomposition")
        b = poly.bbox()
        rect.append((b.left, b.bottom, b.right, b.top))
    require(sum(map(square_area, rect)) == metal, "metal decomposition")
    if name == "M2" and fine is not None:
        chosen, stats = refine.optimize(fine, exe, domain, rect, metal)
        if solver is not None:
            chosen, stats = local.improve(
                solver,
                prior["design"],
                rect,
                domain.right,
                domain.top,
                chosen,
                stats,
                fine,
            )
        require(
            stats["total_nm2"] <= prior["upper_nm2"], "exceeds computed upper bound"
        )
        return chosen, stats
    options = {}
    threshold = 25 if name == "TM1" else 35
    target = 32 if name == "TM1" else 37
    for view in ("top",) if name == "TM1" else ("strict", "manual"):
        scores = [trial(exe, domain, rect, metal, view, k) for k in (0, 1)]
        options[view] = [total for total, _ in scores]
        best = max(range(2), key=lambda k: scores[k][0])
        if 100 * scores[best][0] >= threshold * area:
            break
    chosen = sorted(balance(scores[best][1], (area * target + 99) // 100 - metal))
    total = metal + sum(map(square_area, chosen))
    require(
        total * 100 <= (70 if name == "TM1" else 60) * area, "maximum global coverage"
    )
    if name == "M2":
        require(total <= prior["upper_nm2"], "counterexample to reported bound")
    return chosen, {
        "policy": view,
        "axis": best,
        "total_nm2": total,
        "unthinned_nm2": options,
        "count": len(chosen),
        "rectangles_sha256": digest(formatted(chosen)),
    }


def insert(raw, levels):
    """Append new filler polygons immediately before the unique top ENDSTR."""
    cuts = []
    p = 0
    while p < len(raw):
        n, tag = unpack_from(">HH", raw, p)
        require(n >= 4 and n % 2 == 0 and p + n <= len(raw), "record")
        if tag == 0x0606:
            cell = raw[p + 4 : p + n].rstrip(b"\0").decode("ascii")
        if tag == 0x0700 and cell == TOP:
            cuts.append(p)
        p += n
    (pos,) = cuts
    added = bytearray()
    for name, layer in LEVELS.items():
        for x, y, u, v in levels[name]:
            added += pack(
                ">10H10i2H",
                4,
                0x0800,
                6,
                0x0D02,
                layer,
                6,
                0x0E02,
                22,
                44,
                0x1003,
                x,
                y,
                x,
                v,
                u,
                v,
                u,
                y,
                x,
                y,
                4,
                0x1100,
            )
    result = raw[:pos] + added + raw[pos:]
    require(
        added and result[:pos] + result[pos + len(added) :] == raw, "original changed"
    )
    return result, {"position": pos, "length": len(added), "sha256": digest(added)}


def readback(db, layout, path, levels, report):
    after = db.Layout()
    after.read(str(path))
    new = after.top_cell()
    original = layout.top_cell()
    require(
        new.bbox() == original.bbox()
        and after.dbu == layout.dbu
        and new.name == original.name == TOP,
        "changed origin or extent",
    )
    for name, layer in LEVELS.items():
        facts = report[name]
        low, high, step, margin, gap = VIEWS[facts["policy"]]
        if "edge_nm" in facts:
            require(
                name == "M2" and facts["policy"] == "combined",
                "explicit edge test only",
            )
            margin = facts["edge_nm"]
        drawing = db.Region(original.begin_shapes_rec(layout.layer(layer, 0))).merged()
        fill = db.Region(new.begin_shapes_rec(after.layer(layer, 22)))
        require(fill.count() == len(levels[name]), "geometry count")
        # Intersecting half-gap halos imply inadequate clearance.
        radius = gap // 2
        enlarged = db.Region()
        area = 0
        shapes = []
        for poly in fill.each():
            require(poly.is_box(), "filler geometry")
            b = poly.bbox()
            q = (b.left, b.bottom, b.right, b.top)
            require(
                all(v % step == 0 for v in q)
                and low <= b.width() <= high
                and low <= b.height() <= high,
                "filler dimensions",
            )
            outer = b.enlarged(radius)
            enlarged.insert(outer)
            area += outer.area()
            shapes.append(q)
        require(
            sorted(shapes) == levels[name]
            and (facts["policy"] == "combined" or enlarged.merged().area() == area),
            "filler gap or byte recovery",
        )
        require(
            (fill - db.Region(new.bbox().enlarged(-margin))).is_empty()
            and (
                facts["policy"] == "combined"
                or (drawing.sized(margin) & fill).is_empty()
            ),
            "filler clearance",
        )
        if facts["policy"] == "combined":
            # Independent GDS parser supplies undecomposed wire and via boxes.
            from .combine import verify as distance_test
            from .stream import boxes

            metal = boxes((path.parent / "as_delivered.gds").read_bytes())
            distance_test(
                shapes, metal, new.bbox().right, new.bbox().top, setback=margin
            )
        require(
            (drawing + fill).merged().area() == facts["total_nm2"], "final coverage"
        )


def source(key, fetch):
    if key.startswith("panel_"):
        from manufacturing.panels import bounds

        return bounds.package(key.removeprefix("panel_"), fetch)
    if key.startswith("outline_"):
        from bench.lineage.outline.sources import inspect

        report, files = inspect(key.removeprefix("outline_"), fetch)
        return files, report["run"], None
    if key in ("monitor_calibration", "monitor_later"):
        from manufacturing.monitor import inspect

        report, files = inspect(key.removeprefix("monitor_"), fetch)
        return files, report["run"], None
    if key == "practice_calibration":
        from manufacturing.calibration import inspect

        report, files, _ = inspect(fetch)
        return files, report["run"], None
    if key == "accumulator_two":
        from asic.recurrence import evidence

        panel = json.loads((evidence.BASE / "silicon-checks/two.json").read_bytes())
        return evidence.inputs("two", fetch)[2], panel["run"], panel["devices"]
    if key == "sv1":
        return verify()[0][1], binding(key)[1]["run"], None
    if key == "accumulator_area":
        panel = json.loads(TARGET.read_bytes())
        ref = json.loads((ROOT / "asic/accumulator/input/area.json").read_bytes())
        inputs = tree(ref["evidence"], fetch)
        require(
            digest(inputs["manifest.json"]) == ref["manifest_sha256"], "one-tile origin"
        )
        return inputs, panel["run"], panel["devices"]
    return original(key, fetch), binding(key)[1]["run"], None


def attempt(
    key,
    pdk,
    fetch,
    exe,
    expected,
    do_tools,
    fine=None,
    solver=None,
    *,
    pair=None,
    strict_pair=False,
    reflections=False,
):
    from klayout import db

    require(db.__version__ == run.TOOL, "reader version")
    folder = exe.parent / key
    folder.mkdir(parents=True, exist_ok=False)
    inputs, origin, counts = source(key, fetch)
    raw = inputs[GDS]
    require(digest(raw) == expected["gds"] == scope(key), "source changed")
    path = folder / "as_delivered.gds"
    path.write_bytes(raw)
    layout = db.Layout()
    layout.read(str(path))
    b = layout.top_cell().bbox()
    require(
        b == db.Box(0, 0, expected["width_nm"], expected["height_nm"])
        and layout.dbu == 0.001,
        "extent or units",
    )
    forbid = {(160, 0), (39, 0), (39, 4), (189, 0)} | {
        (k, dt) for k in LEVELS.values() for dt in (22, 23, 24)
    }
    require(
        not (forbid & {(r.layer, r.datatype) for r in layout.layer_infos()}),
        "outside scope",
    )
    groups = {}
    checks = {}
    for level in LEVELS:
        if (strict_pair or reflections) and level == "M2":
            require(not (strict_pair and reflections), "conflicting fill methods")
            if reflections:
                from manufacturing.panels.reflections import select as select_strict
            else:
                from manufacturing.panels.strict import select as select_strict

            require(
                key.startswith("panel_") and pair is fine is solver is None,
                "controlled strict scan",
            )
            groups[level], checks[level] = select_strict(
                key.removeprefix("panel_"), raw, exe
            )
        elif pair is not None and level == "M2":
            from manufacturing.panels.pairing import check_target

            check_target(key, fine, solver)
            groups[level], checks[level] = pair(raw)
        else:
            groups[level], checks[level] = place(
                exe, layout, level, expected, fine, solver
            )
        print(
            key,
            level,
            checks[level]["policy"],
            checks[level]["count"],
            round(checks[level]["total_nm2"] * 100 / b.area(), 5),
            flush=True,
        )
    if fine is not None and key.startswith("panel_"):
        from manufacturing.panels.repair import compare

        compare(key.removeprefix("panel_"), checks)
    else:
        if fine is not None:
            refine.verify_layers(key, checks)
        if solver is not None:
            local.verify_set(key, checks)
    data, proof = insert(raw, groups)
    path_new = folder / "layout.gds"
    path_new.write_bytes(data)
    readback(db, layout, path_new, groups, checks)
    facts = {
        "design": key,
        "original": digest(raw),
        "diagnostic": digest(data),
        "insert": proof,
        "layers": checks,
        "policy": digest((HERE / "placement.md").read_bytes()),
        "physical": False,
        "approved": False,
        "diagnostic_only": True,
        "operational": False,
        "postfill_pex": False,
    }
    if fine is not None:
        facts["refinement"] = digest((HERE / "refinement.md").read_bytes())
    if solver is not None:
        facts["local"] = digest((HERE / "local.md").read_bytes())
    if do_tools:
        deck, spice = run.setup(pdk)
        cdl = spice.parents[1] / "cdl/sg13cmos5l_stdcell.cdl"
        reference = (
            TARGET.with_suffix("") if counts is not None else sc.HERE / "suite" / key
        )
        if key.startswith("outline_"):
            from bench.lineage.outline.devices import WORK as outline_work

            reference = outline_work / key / "devices"
            require(
                json.loads((reference / "bound.json").read_bytes()) == expected,
                "wrong outline reference for filled diagnostic",
            )
        if key == "accumulator_two":
            reference = ROOT / "asic/recurrence/silicon-checks/two"
        if key.startswith("panel_"):
            from manufacturing.panels import bounds

            mode = key.removeprefix("panel_")
            reference = bounds.locations(mode)[0] / mode
        if key in ("monitor_calibration", "monitor_later"):
            from manufacturing.monitor_devices import WORK

            reference = WORK / key / "devices"
            require(
                json.loads((reference / "bound.json").read_bytes()) == expected,
                "missing reference for filled diagnostic",
            )
        if key == "practice_calibration":
            from manufacturing.calibration_devices import SOURCE, validate

            validate()
            reference = SOURCE
        inv = json.loads((reference / "inventory.json").read_bytes())
        prepared = sc.stage(
            inputs[PNL],
            data,
            spice.read_bytes(),
            cdl.read_bytes(),
            folder,
            expected_counts=counts,
        )
        require(inv == dict(prepared, gds_sha256=digest(raw)), "schematic drift")
        sub = folder / "deck"
        sub.mkdir()
        result = drc.run_deck(key, pdk, sub, origin, data, diagnostic=True)
        facts["rules"] = result
        print(
            "Markers on diagnostic",
            key,
            result["markers"],
            result["violations"],
            flush=True,
        )
        prior = json.loads((reference / "deep.json").read_bytes())["results"]
        compared = {name: run.compare(deck, folder, "deep", name) for name in sc.FAULTS}
        for name, outcome in compared.items():
            require(outcome["match"] is (name == "reference"), "unexpected LVS result")
        facts["lvs"] = {
            "original_pairs": digest(formatted(prior)),
            "new_pairs": digest(formatted(compared)),
            "identical": prior == compared,
            "outcomes": {k: v["match"] for k, v in compared.items()},
        }
        (folder / "comparisons.json").write_bytes(formatted(compared))
    require(
        path.read_bytes() == raw and path_new.read_bytes() == data, "stream modified"
    )
    return facts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdk", type=Path, default=Path("build/ihp"))
    p.add_argument("--design", choices=("all", *NAMES), default="sv1")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--geometry-only", action="store_true")
    p.add_argument("--check", action="store_true")
    methods = p.add_mutually_exclusive_group()
    methods.add_argument("--refine", action="store_true")
    methods.add_argument("--local", action="store_true")
    args = p.parse_args()
    pdk = args.pdk.resolve()
    stage = "local" if args.local else "refined" if args.refine else "diagnostics"
    root = BASE / stage if stage != "diagnostics" else BASE
    root.mkdir(exist_ok=True, parents=True)
    if not args.geometry_only:
        subprocess.run(["git", "-C", pdk, "diff", "--exit-code", "HEAD"], check=True)
    exe = root / "place"
    compile_placer(exe)
    fine = None
    solver = None
    keys = NAMES
    if args.local or args.refine:
        keys = local.OPEN if args.local else refine.OPEN
        fine = root / "refine"
        refine.build(fine)
        require(args.design in ("all", *keys), "outside diagnostic panel")
    if args.local:
        solver = root / "solver"
        local.build(solver)
    targets = audit()
    (root / "receipts").mkdir(exist_ok=True)
    incomplete = []
    for key in keys if args.design == "all" else [args.design]:
        try:
            record = attempt(
                key,
                pdk,
                args.fetch,
                exe,
                targets[key],
                not args.geometry_only,
                fine,
                solver,
            )
            print(
                "DIAGNOSTIC",
                json.dumps(record, sort_keys=True, separators=(",", ":")),
                flush=True,
            )
            summary = formatted(record)
            path = root / "receipts" / (key + ".json")
            path.write_bytes(summary)
            print("Verified copy", key, digest(summary), flush=True)
            if args.check:
                require(
                    summary == (HERE / stage / path.name).read_bytes(),
                    "different diagnostic",
                )
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
            print("NO DECISION", key, str(error), flush=True)
            incomplete.append(key)
    require(not incomplete, "incomplete evidence for " + repr(incomplete))


if __name__ == "__main__":
    main()
