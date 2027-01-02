"""Recover junction footprints from a small audited subset of SKY130 cell GDS.

Only these flat, orthogonal, two-rail layouts are supported. This is neither a
foundry LVS deck nor an interconnect extractor. Every transistor must match the
released schematic up to source/drain orientation and internal-node spelling.
"""

import json
import struct
import urllib.request
from collections import defaultdict
from decimal import Decimal
from fractions import Fraction
from itertools import chain, pairwise

from .inputs import DEFAULT, HERE, UPSTREAM, blob, check, digest, inputs


def layouts(root=DEFAULT, fetch=False):
    m = json.loads((HERE / "layouts.json").read_text())
    check(
        m["source"] == UPSTREAM[1]
        and m["revision"]
        == json.loads((HERE / "inputs.json").read_text())[UPSTREAM[1]]["rev"],
        "Different layout source",
    )
    out = {}
    for entry, oid in m["cells"].items():
        name = entry.split("/")[-1]
        short = name.removeprefix("sky130_fd_sc_hd__").removesuffix(".gds")
        check(
            entry == f"cells/{short.rsplit('_', 1)[0]}/sky130_fd_sc_hd__{short}.gds"
            and short.replace("_", "").isalnum(),
            "Layout name",
        )
        path = root / name
        check(not path.is_symlink(), "Layout path")
        if not path.exists() and fetch:
            url = f"https://raw.githubusercontent.com/{m['source']}/{m['revision']}/{entry}"
            with urllib.request.urlopen(url, timeout=60) as resp:
                raw = resp.read(100001)
                check(
                    resp.status == 200 and len(raw) < 100001 and blob(raw) == oid, name
                )
            root.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as fd:
                fd.write(raw)
        data = path.read_bytes()
        check(blob(data) == oid, name)
        out[short] = data
    return out


def decode(data):
    shapes = defaultdict(list)
    labels = []
    i = 0
    units = 0
    structures = 0
    element = None
    while i < len(data):
        n, op, _ = struct.unpack_from(">HBB", data, i)
        check(n >= 4 and n % 2 == 0 and i + n <= len(data), "Record length")
        w = data[i + 4 : i + n]
        i += n
        iv = int.from_bytes(w, signed=True)
        if op == 3:
            check(
                w.hex() == "3e4189374bc6a7f03944b82fa09b5a54",
                "Expected a nanometre grid",
            )
            units += 1
        if op == 5:
            structures += 1
        check(
            op not in (10, 11, 21, 45, 48, 49),
            "No subcells, boxes, nodes or path extensions",
        )
        if op in (8, 9, 12):
            element = op
            width = 0
            kind = 0
            layer = purpose = points = None
        if op == 13:
            layer = iv
        if op in (14, 22):
            purpose = iv
        if op == 15:
            width = iv
        if op == 33:
            kind = iv
        if op == 16:
            points = list(struct.iter_unpack(">ii", w))
        if op == 25:
            label = w.rstrip(b"\0").decode("ascii")
        if op == 17:
            check(
                element
                and points is not None
                and layer is not None
                and purpose is not None,
                "Incomplete geometry",
            )
            if element == 12:
                if layer in (67, 68) and purpose == 5:
                    check(len(points) == 1, "Pin shape")
                    labels.append((label, layer, *points[0]))
            elif 64 <= layer <= 74 and purpose in (20, 44):
                check(
                    (layer, purpose)
                    in (
                        (64, 20),
                        (65, 20),
                        (66, 20),
                        (66, 44),
                        (67, 20),
                        (67, 44),
                        (68, 20),
                    ),
                    "Unsupported drawing layer",
                )
                if element == 9:
                    check(
                        kind == 0
                        and width > 0
                        and width % 2 == 0
                        and layer == 68
                        and len(points) == 2,
                        "Only flush-ended metal-1 rails",
                    )
                    (x, y), (z, a) = points
                    check(a == y and x != z, "Not a horizontal rail")
                    h = width // 2
                    points = [
                        (x, y - h),
                        (x, y + h),
                        (z, y + h),
                        (z, y - h),
                        (x, y - h),
                    ]
                check(
                    len(points) >= 5
                    and points[0] == points[-1]
                    and all(
                        (a == b) != (c == d) for (a, c), (b, d) in pairwise(points)
                    ),
                    "Not a closed Manhattan polygon",
                )
                shapes[layer, purpose].append(points)
            element = None
    check(
        units == structures == 1 and labels and element is None,
        "Not a single flat cell",
    )
    return shapes, labels


def components(tiles):
    unseen = set(tiles)
    while unseen:
        stack = [unseen.pop()]
        result = set()
        while stack:
            x, y = stack.pop()
            result.add((x, y))
            for point in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if point in unseen:
                    unseen.remove(point)
                    stack.append(point)
        yield result


def unique(values, what):
    options = set(values)
    check(len(options) == 1, (what, len(options)))
    return next(iter(options))


def extract(data):
    polygons, labels = decode(data)
    xs, ys = (
        sorted({p[axis] for polys in polygons.values() for poly in polys for p in poly})
        for axis in (0, 1)
    )

    def fill(poly):
        # Sweep between every two consecutive y coordinates on the combined grid.
        tiles = set()
        for j, y in enumerate(ys[:-1]):
            cuts = sorted(
                xs.index(x)
                for (x, v), (u, w) in pairwise(poly)
                if x == u and min(v, w) <= y < max(v, w)
            )
            check(len(cuts) % 2 == 0, "Open scanline")
            for a, b in zip(cuts[::2], cuts[1::2]):
                tiles.update((i, j) for i in range(a, b))
        check(tiles, "Empty polygon")
        return tiles

    layers = {k: set().union(*map(fill, v)) for k, v in polygons.items()}
    well, diff, poly = (layers[i, 20] for i in (64, 65, 66))
    gates = diff & poly
    surfaces = {}
    lookup = {}
    parent = []
    for layer, tiles in (
        (65, diff - gates),
        (66, poly),
        (67, layers[67, 20]),
        (68, layers[68, 20]),
    ):
        index = lookup[layer] = {}
        for group in sorted(components(tiles), key=min):
            node = len(parent)
            parent.append(node)
            surfaces[node] = group
            index.update(dict.fromkeys(group, node))

    def root(x):
        while parent[x] != x:
            x = parent[x]
        return x

    for layer, bottom in ((66, (65, 66)), (67, (67,))):
        for cut in polygons[layer, 44]:
            region = fill(cut)

            def contact(ls, region=region):
                return unique(
                    (lookup[i][t] for i in ls for t in region if t in lookup[i]),
                    "Contact",
                )

            upper = contact((layer + 1,))
            lower = contact(bottom)
            parent[root(upper)] = root(lower)
    pins = {}
    for label, layer, x, y in labels:
        net = unique(
            (
                root(node)
                for (i, j), node in lookup[layer].items()
                if xs[i] <= x <= xs[i + 1] and ys[j] <= y <= ys[j + 1]
            ),
            "Pin " + label,
        )
        check(pins.setdefault(net, label) == label, "Shorted pins")
    check(len(set(pins.values())) == len(pins), "Open pin")
    devices = []
    edges = defaultdict(list)
    for chan in sorted(components(gates), key=min):
        first = min(i for i, j in chan)
        last = max(i for i, j in chan)
        start = min(j for i, j in chan)
        stop = max(j for i, j in chan)
        check(
            len(chan) == (1 + last - first) * (1 + stop - start)
            and (not chan & well or chan <= well),
            "Nonrectangular or mixed channel",
        )
        gate = unique((root(lookup[66][t]) for t in chan), "Gate")
        terminals = []
        length = xs[last + 1] - xs[first]
        width = ys[stop + 1] - ys[start]
        check(length == 150 and width > length, "Only vertical core gates")
        for i in (first - 1, last + 1):
            island = unique(
                (lookup[65][i, j] for j in range(start, stop + 1)), "Diffusion edge"
            )
            edges[island].append(width)
            terminals.append(island)
        devices.append(("p" if chan <= well else "n", width, gate, *terminals))
    check(set(edges) == set(lookup[65].values()), "Unmatched diffusion")
    geom = {}
    for island, widths in edges.items():
        tiles = surfaces[island]
        area = perimeter = 0
        for i, j in tiles:
            dx, dy = xs[i + 1] - xs[i], ys[j + 1] - ys[j]
            area += dx * dy
            perimeter += dy * int((i - 1, j) not in tiles) + dy * int(
                (i + 1, j) not in tiles
            )
            perimeter += dx * int((i, j - 1) not in tiles) + dx * int(
                (i, j + 1) not in tiles
            )
        # Split by adjacent channel width. Each terminal's perimeter includes
        # its gate edge, as required by perimeter mode 1 in the device deck.
        geom[island] = (area, perimeter, sum(widths))

    def terminal(i, w):
        a, p, total = geom[i]
        return root(i), Fraction(a * w, total), Fraction(p * w, total)

    physical = [(t, w, g, terminal(d, w), terminal(s, w)) for t, w, g, d, s in devices]
    return pins, physical, geom


def match(data, schematic):
    pins, devices, geom = extract(data)
    order = []
    for row in schematic.splitlines():
        if row.startswith(".subckt "):
            ports = set(row.split()[2:]) - {"VPB", "VNB"}
            check(ports == set(pins.values()), ("Port identities", ports, pins))
        if not row.startswith("X"):
            continue
        _, d, g, s, b, model, width, length = row.split()
        polarity = {"sky130_fd_pr__pfet_01v8_hvt": "p", "sky130_fd_pr__nfet_01v8": "n"}[
            model
        ]
        check(
            b == ("VPB" if polarity == "p" else "VNB")
            and Decimal(length[2:-1]) == 150000
            and width.endswith("u"),
            "Bulk or length",
        )
        order.append((polarity, Decimal(width[2:-1]) / 1000, g, d, s))
    check(len(order) == len(devices), "Transistor count")

    def matches(index, assigned, left, fields):
        if not left:
            yield tuple(fields)
            return
        t, w, gate, d, s = order[index]
        for j in sorted(left):
            ty, width, g, fst, snd = devices[j]
            if t != ty or w != width:
                continue
            for left_pin, right_pin in ((fst, snd), (snd, fst)):
                m = assigned.copy()
                links = ((g, gate), (left_pin[0], d), (right_pin[0], s))
                if all(m.setdefault(key, val) == val for key, val in links) and len(
                    m
                ) == len(set(m.values())):
                    yield from matches(
                        index + 1,
                        m,
                        left - {j},
                        fields + [(*left_pin[1:], *right_pin[1:])],
                    )

    options = set(matches(0, pins, set(range(len(devices))), []))
    check(options, "No schematic match")

    # An identical parallel finger can trade positions with its neighbour.
    # Require the *same* terminal geometry multiset after canonicalizing D/S
    # within an identical device class. Keep one real match, without averaging.
    def canonical(rows):
        detail = []
        for (t, w, g, d, s), (a, p, b, q) in zip(order, rows, strict=True):
            detail.append((t, w, g, tuple(sorted(((d, a, p), (s, b, q))))))
        return tuple(sorted(detail))

    unique((canonical(o) for o in options), "Distinct device assignments")
    values = min(options)
    flat = list(chain.from_iterable(values))
    check(
        sum(flat[::2]) == sum(v[0] for v in geom.values())
        and sum(flat[1::2]) == sum(v[1] for v in geom.values()),
        "Junction conservation",
    )
    return values


def augment(data, schematic):
    pairs = match(data, schematic)
    values = iter(pairs)
    lines = []
    for line in schematic.splitlines():
        if line.startswith("X"):
            a, p, b, q = next(values)
            line += f" ad={float(a / 10**6):.12g} pd={float(p / 1000):.12g} as={float(b / 10**6):.12g} ps={float(q / 1000):.12g}"
        lines.append(line)
    return "\n".join(lines) + "\n"


def enhanced(files, drawings):
    result = files.copy()
    for name, raw in drawings.items():
        filename = f"sky130_fd_sc_hd__{name}.spice"
        result[filename] = augment(raw, files[filename])
    return result


def layout_library(files, drawings, full=False, corner="tt"):
    from .models import library

    out = library(files, set(drawings), full, corner)
    after = enhanced(files, drawings)
    for key in sorted(drawings):
        name = f"sky130_fd_sc_hd__{key}.spice"
        check(out.count(files[name]) == 1, "Expected one original subcircuit")
        out = out.replace(files[name], after[name])
    return out


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    refs = inputs(fetch=args.fetch)
    for name, data in layouts(fetch=args.fetch).items():
        text = refs[f"sky130_fd_sc_hd__{name}.spice"]
        try:
            rows = match(data, text)
            print(
                name,
                len(rows),
                "transistors",
                digest(augment(data, text).encode())[:14],
                flush=True,
            )
        except Exception:
            print("Failed", name, flush=True)
            raise
