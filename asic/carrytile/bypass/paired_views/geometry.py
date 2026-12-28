"""Independent geometry and label comparisons with the pinned KLayout reader.

The input drawings are the unfilled, isolated review copies. A zero XOR is
a preservation check. It says nothing about density or an integrated die.
"""

import argparse
from collections import Counter
from importlib.metadata import version
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..pair.replay import OLD, TOPS
from . import stage


def read(db, path, names):
    layout = db.Layout()
    layout.read(str(path))
    top = sorted(c.name for c in layout.top_cells())
    require(
        top == sorted(names) and abs(layout.dbu - 0.001) < 1e-12,
        "top or database unit mismatch",
    )
    return layout


def layers(layout):
    indices = layout.layer_indexes()
    table = {}
    for i in indices:
        spec = layout.get_info(i)
        table[(spec.layer, spec.datatype)] = i
    require(len(table) == len(indices), "ambiguous layer")
    return table


def footprint(db, top, index):
    """Coordinates are integer nanometres. Compare label multiplicities too."""
    if index is None:
        return db.Region(), Counter()
    region = db.Region(top.begin_shapes_rec(index))
    words = Counter()
    it = top.begin_shapes_rec(index)
    while not it.at_end():
        shape = it.shape()
        if shape.is_text():
            text = shape.text
            p = it.itrans() * db.Point(text.x, text.y)
            words[(text.string, p.x, p.y)] += 1
        else:
            require(
                shape.is_box()
                or shape.is_polygon()
                or shape.is_path()
                or shape.is_simple_polygon(),
                "unrecognized shape",
            )
        it.next()
    return region, words


def compare(db, library, name, alternatives):
    source = library.cell(name)
    left = layers(library)
    tables = [layers(view) for view, _, _ in alternatives]
    all_layers = set(left).union(*tables)
    rows = []
    for layer in sorted(all_layers):
        region, labels = footprint(db, source, left.get(layer))
        for table, (view, target, origin) in zip(tables, alternatives, strict=True):
            other, words = footprint(db, view.cell(target), table.get(layer))
            require(
                (region ^ other).is_empty(), f"mask mismatch {origin} {name} {layer}"
            )
            require(labels == words, f"label mismatch {origin} {name} {layer}")
        if not region.is_empty() or labels:
            rows.append(
                {
                    "layer": layer,
                    "area_nm2": region.area(),
                    "labels": sum(labels.values()),
                    "label_sha256": digest(formatted(sorted(labels.items()))),
                }
            )
    require(rows and any(row["labels"] for row in rows), "empty layout")
    return rows


def negative_controls(db, layout, name):
    index = next(
        i for i in layout.layer_indexes() if not layout.cell(name).shapes(i).is_empty()
    )
    original, words = footprint(db, layout.cell(name), index)
    box = layout.cell(name).bbox()
    # Make independent in-memory copies and test the production comparator.
    for kind in ("label", "mask"):
        copy = layout.dup()
        shapes = copy.cell(name).shapes(index)
        x, y = box.right + 25, box.top + 25
        if kind == "label":
            shapes.insert(db.Text("added", db.Trans(x, y)))
        else:
            shapes.insert(db.Box(x, y, x + 5, y + 5))
        try:
            compare(db, layout, name, [(copy, name, "control")])
        except ValueError as exc:
            require(
                str(exc).startswith(kind + " mismatch control"),
                "unrelated control failure",
            )
        else:
            raise ValueError("missed " + kind + " control")
    unchanged, after = footprint(db, layout.cell(name), index)
    require(
        (unchanged ^ original).is_empty() and words == after,
        "control changed reference",
    )


def build(db, items, parents, path):
    require(
        not path.exists() and path.resolve() == path.absolute(),
        "use an empty destination",
    )
    path.mkdir(parents=True)
    library_path = path / "both.gds"
    library_path.write_bytes(items["both.gds"])
    library = read(db, library_path, TOPS)
    require(library.cells() == 43, "combined cell count")
    summaries = []
    for top, parent in zip(TOPS, parents, strict=True):
        sub = path / top
        sub.mkdir()
        for suffix in ("gds", "oas"):
            (sub / (OLD + "." + suffix)).write_bytes(
                parent["submission/" + OLD + "." + suffix]
            )
        old_gds = read(db, sub / (OLD + ".gds"), [OLD])
        old_oas = read(db, sub / (OLD + ".oas"), [OLD])
        raw = items[f"{top}/submission/{top}.gds"]
        (sub / (top + ".gds")).write_bytes(raw)
        new_gds = read(db, sub / (top + ".gds"), [top])
        # The original OASIS name table may be compressed. Regenerate by
        # format-aware rename and inspect the saved file, not the live copy.
        renamed = old_oas.dup()
        renamed.cell(OLD).name = top
        new_oas_path = sub / (top + ".oas")
        renamed.write(str(new_oas_path))
        new_oas = read(db, new_oas_path, [top])
        rows = compare(
            db,
            library,
            top,
            [
                (old_gds, OLD, "original GDS"),
                (old_oas, OLD, "original OASIS"),
                (new_gds, top, "separate GDS"),
                (new_oas, top, "renamed OASIS"),
            ],
        )
        result = {
            "name": top,
            "original_gds": digest(parent["submission/" + OLD + ".gds"]),
            "original_oas": digest(parent["submission/" + OLD + ".oas"]),
            "named_gds": digest(raw),
            "named_oas": digest(new_oas_path.read_bytes()),
            "layer_summary": digest(formatted(rows)),
            "layers": rows,
            "label_count": sum(row["labels"] for row in rows),
            "xor_nm2": 0,
        }
        print(
            "::notice title=KLayout::",
            top,
            len(rows),
            "layers",
            result["label_count"],
            "texts",
            result["layer_summary"],
            "zero XOR",
        )
        summaries.append(result)
    negative_controls(db, library, TOPS[0])
    return summaries


def main():
    from klayout import db

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    require(version("klayout") == "0.30.14", "unexpected layout reader")
    with stage.repository(args.fetch) as repo:
        items, parents, record = stage.checked(repo)
    summaries = build(db, items, parents, args.out)
    result = {
        "schema": "sv-e-pair-mask-1",
        "klayout": version("klayout"),
        "identity": digest(formatted(record)),
        "compared": summaries,
        "controls": ["mask", "label"],
        "decision": "HOLD",
        "integrated": False,
        "fabrication_approval": False,
    }
    raw = formatted(result)
    require(
        digest(raw)
        == "2fdf0fbb084509769ff323a385cfb3ee11ce85bdcfcfce0e00d1a13928e5f66d",
        "different geometry receipt on the pinned reader",
    )
    (args.out / "comparison.json").write_bytes(raw)
    print(
        "::notice title=Layout check::",
        digest(raw),
        "both injected discrepancies rejected. HOLD.",
    )


if __name__ == "__main__":
    main()
