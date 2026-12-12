"""Write experimental GDS and independently extract conductive clusters from disk.

This file runs no foundry deck. It is a targeted metal/pin audit.
"""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from itertools import groupby
import klayout.db as db

from access import DY, STRIPES
from layout import (
    PITCH,
    NX,
    NY,
    X0,
    Y0,
    H,
    WIDTH,
    HEIGHT,
    check_template,
    pin_rectangles,
    CHIP,
)
from library import CMOS, verify

LAYERS = (8, 19, 10, 29, 30, 49, 50)
STDCELL = CMOS / "gds/sg13cmos5l_stdcell.gds"
TOP = "sv1_route_study"
X = 422
PLANE = X * 748
METAL = {2: 10, 3: 30, 4: 50}
VIA = {1: 19, 2: 29, 3: 49}


def xyz(u):
    return u % X, (u % PLANE) // X, 2 + u // PLANE


def trees(d, pins):
    seen = set()
    with (d / "tree.txt").open() as f:
        for row in f:
            net, length = map(int, row.split())
            if str(net) not in pins or net in seen:
                raise ValueError("foreign or repeated net")
            seen.add(net)
            edges = []
            nodes = set()
            for _ in range(length):
                a, b = map(int, next(f).split())
                if nodes and a not in nodes or b in nodes or a == b:
                    raise ValueError("not a tree")
                nodes.update((a, b))
                u, v = xyz(a), xyz(b)
                if not (
                    0 < u[0] <= 420
                    and 0 < u[1] <= 746
                    and 2 <= u[2] <= 4
                    and 0 < v[0] <= 420
                    and 0 < v[1] <= 746
                    and 2 <= v[2] <= 4
                ):
                    raise ValueError("off die")
                if sum(abs(i - j) for i, j in zip(u, v)) != 1:
                    raise ValueError("nonlocal step")
                if u[2] == v[2] and (u[2] == 3) != (u[1] == v[1]):
                    raise ValueError("off axis")
                edges.append((a, b))
            if not all(
                x + X * y + PLANE * (z - 2) in nodes for x, y, z, *_ in pins[str(net)]
            ):
                raise ValueError(f"open terminal, net {net}")
            yield net, nodes, edges
    if seen != set(map(int, pins)):
        raise ValueError("missing routes")


def load(d):
    return json.loads((d / "design.json").read_text()), json.loads(
        (d / "pins.json").read_text()
    )


def consecutive(ns):
    for _, group in groupby(enumerate(sorted(ns)), key=lambda t: t[1] - t[0]):
        row = list(group)
        yield row[0][1], row[-1][1]


def fill(inst):
    rows = defaultdict(list)
    for c in inst.values():
        rows[c["y"]].append((c["x"], c["x"] + c["w"]))
    for i in range(NY):
        y = Y0 + i * H
        pos = X0
        end = X0 + NX * PITCH
        for l, r in sorted(rows[y]) + [(end, end)]:
            if pos > l or (l - pos) % PITCH or r > end:
                raise ValueError("row legalization")
            while pos < l:
                n = next(w for w in (8, 4, 2, 1) if pos + w * PITCH <= l)
                yield dict(x=pos, y=y, flip=i % 2, type=f"sg13cmos5l_fill_{n}")
                pos += PITCH * n
            pos = r


def write(d):
    design, pins = load(d)
    lib = db.Layout()
    lib.read(str(STDCELL))
    if abs(lib.dbu - 0.001) > 1e-10:
        raise ValueError("unexpected DBU")
    top = lib.create_cell(TOP)

    def add(c):
        shift = db.Trans(
            db.Trans.M0 if c["flip"] else db.Trans.R0, c["x"], c["y"] + H * c["flip"]
        )
        sub = lib.cell(c["type"])
        if sub is None:
            raise ValueError(c["type"])
        if sub.bbox(lib.layer(189, 4)).height() != H:
            raise ValueError("unexpected cell height")
        top.insert(db.CellInstArray(sub.cell_index(), shift))

    for c in design["instances"].values():
        add(c)
    fillers = list(fill(design["instances"]))
    for c in fillers:
        add(c)
    layer = {key: top.shapes(lib.layer(key, 0)) for key in LAYERS}

    def rectangle(k, x, y, w, h):
        layer[k].insert(db.Box(x - w, y - h, x + w, y + h))

    def via(k, x, y):
        rectangle(VIA[k], x, y, 95, 95)

    for net, x, y, w, h in pins["contacts"]:
        rectangle(8, x, y, w, h)
        via(1, x, y)
        rectangle(10, x, y, 100, 145)
    # Every supplied pad is preserved in Metal4. Use the actual template,
    # with text on the label layer. No TopMetal1 project signals.
    for name, (x, y) in check_template().items():
        rectangle(50, x, y, 150, 500)
        top.shapes(lib.layer(50, 2)).insert(db.Box(x - 150, y - 500, x + 150, y + 500))
        top.shapes(lib.layer(50, 25)).insert(db.Text(name, db.Trans(x, y)))
    for j, s in enumerate(STRIPES):
        hi = (81 if j % 2 else 82) * H
        lo = (1 if j % 2 else 2) * H
        layer[50].insert(db.Box(s * PITCH - 1050, lo - 300, s * PITCH + 1050, hi + 300))
        top.shapes(lib.layer(50, 25)).insert(
            db.Text("VDD" if j % 2 == 0 else "VSS", db.Trans(s * PITCH, lo))
        )
    for supply, sx, t, a, b in pins["supplies"]:
        y = t * DY
        for k in (10, 30):
            layer[k].insert(db.Box(a * PITCH - 145, y - 105, b * PITCH + 145, y + 105))
        for x in (a * PITCH, b * PITCH):
            for v in (1, 2, 3):
                via(v, x, y)
    lengths = Counter()
    for net, nodes, edges in trees(d, pins["terminals"]):
        lines = defaultdict(set)
        for n in nodes:
            x, y, l = xyz(n)
            if l == 3:
                lines[(l, y)].add(x)
            else:
                lines[(l, x)].add(y)
        for (l, k), ns in lines.items():
            for lo, hi in consecutive(ns):
                if l == 3:
                    box = db.Box(
                        lo * PITCH - 345, k * DY - 105, hi * PITCH + 345, k * DY + 105
                    )
                else:
                    box = db.Box(
                        k * PITCH - 120, lo * DY - 300, k * PITCH + 120, hi * DY + 300
                    )
                layer[METAL[l]].insert(box)
        for u, v in edges:
            x, y, l = xyz(u)
            other = xyz(v)[2]
            if l != other:
                via(min(l, other), x * PITCH, y * DY)
                lengths["internal_vias"] += 1
            else:
                lengths[f"M{l}_nm"] += PITCH if l == 3 else DY
    options = db.SaveLayoutOptions()
    options.gds2_write_timestamps = False
    options.select_cell(top.cell_index())
    lib.write(str(d / "study.gds"), options)
    return {
        "fillers": len(fillers),
        "signal_contacts": len(pins["contacts"]),
        **lengths,
    }


def audit(d):
    design, pins = load(d)
    stream = d / "study.gds"
    g = db.Layout()
    g.read(str(stream))
    top = g.cell(TOP)
    if not top or g.dbu != 0.001:
        raise ValueError("missing study cell")
    lookup = {c["type"]: c for c in design["instances"].values()}
    diff = {}
    for name in lookup:
        boundary = g.cell(name).bbox(g.layer(189, 4))
        if (boundary.width(), boundary.height()) != (lookup[name]["w"], H):
            diff[name] = [boundary.width(), boundary.height()]
    if diff:
        raise ValueError(f"cell size mismatch {diff}")
    # Flatten just the conductive layers. This is a pin-level comparison,
    # not extraction of transistor diffusion or a device-level LVS deck.
    conductors = {
        k: db.Region(top.begin_shapes_rec(g.layer(k, 0))).merged() for k in LAYERS
    }
    ext = db.LayoutToNetlist("SV1", g.dbu)
    for k, r in conductors.items():
        ext.register(r, str(k))
        ext.connect(r)
    for i, j in zip(LAYERS, LAYERS[1:]):
        ext.connect(conductors[i], conductors[j])
    ext.extract_netlist()
    bound = defaultdict(set)
    contacts = Counter()
    missing = []

    def probe(w, k, x, y, source):
        n = ext.probe_net(conductors[k], db.Point(x, y))
        if n is None:
            missing.append((w, k, x, y, source))
            return
        bound[w].add(n.cluster_id)
        contacts[w] += 1

    # Probe from LEF signal and supply pin coordinates rather than tree coordinates.
    terminals = pin_rectangles()
    for key, c in design["instances"].items():
        for pin, w in c["pins"].items():
            x1, y1, x2, y2 = terminals[c["type"]][pin][0]
            y = (y1 + y2) // 2
            probe(
                w,
                8,
                c["x"] + (x1 + x2) // 2,
                c["y"] + (H - y if c["flip"] else y),
                key + "/" + pin,
            )
        for high in (0, 1):
            y = c["y"] + H * (high ^ c["flip"])
            probe("VDD" if high else "VSS", 8, c["x"] + c["w"] // 2, y, key)
    for pin, (x, y) in check_template().items():
        probe(design["io"][pin], 50, x, y, pin)
    clusters = defaultdict(list)
    for net, ids in bound.items():
        for i in ids:
            clusters[i].append(net)
    shorts = [v for v in clusters.values() if len(v) > 1]
    opens = [net for net, ids in bound.items() if len(ids) != 1]
    expected = set(map(int, pins["terminals"])) | {"VDD", "VSS"}
    if set(bound) != expected:
        opens += list(expected - set(bound))
    checks = {}
    for k, region in conductors.items():
        spacing = {8: 180, 19: 220, 29: 220, 49: 220}.get(k, 210)
        width = {8: 160, 19: 190, 29: 190, 49: 190}.get(k, 200)
        area = {8: 90000, 10: 144000, 30: 144000, 50: 144000}.get(k, 0)
        for label, issues in [
            ("width", region.width_check(width)),
            ("space", region.space_check(spacing)),
        ]:
            checks[f"{k}_{label}"] = issues.size()
            if issues.size():
                print(
                    k,
                    label,
                    issues.size(),
                    [str(p) for _, p in zip(range(3), issues.each())],
                    flush=True,
                )
        checks[f"{k}_area"] = sum(p.area() < area for p in region.each())
    failures = sum(checks.values())
    result = dict(
        domain="experimental_routing",
        sha256=hashlib.sha256(stream.read_bytes()).hexdigest(),
        klayout=db.__version__,
        physical_instances=sum(1 for _ in top.each_inst()),
        probed=sum(contacts.values()),
        expected_nets=len(expected),
        observed_clusters=len(clusters),
        unmapped=len(missing),
        shorts=len(shorts),
        opens=len(opens),
        metal_checks=checks,
        screen_errors=failures,
        foundry_signoff=False,
    )
    print(result, flush=True)
    if opens or shorts or missing:
        print(
            "Open",
            opens[:12],
            "shorts",
            shorts[:12],
            "missing",
            missing[:3],
            flush=True,
        )
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("layout", choices=["paired", "swapped"])
    p.add_argument("--read-only", action="store_true")
    a = p.parse_args()
    verify()
    d = CHIP / a.layout
    stats = {} if a.read_only else write(d)
    from guard import fingerprint, require_checks

    before = fingerprint(d)
    r = audit(d)
    r["inputs"] = before
    if before != fingerprint(d):
        raise ValueError("geometry changed during replay")
    require_checks(r, before)
    if not a.read_only:
        (d / "integrity.json").write_text(json.dumps(stats | r, indent=2) + "\n")
    if any(r[k] for k in ("unmapped", "shorts", "opens", "screen_errors")):
        raise SystemExit("Experimental geometry requires repair")


if __name__ == "__main__":
    main()
