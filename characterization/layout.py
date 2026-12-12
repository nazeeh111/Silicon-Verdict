"""Experimental CMOS5L placement. All coordinates in integer nm unless stated."""

import argparse
from collections import defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import re

from library import HERE, CMOS, ROOT, verify
from macro import CHIP, standard_cells, inventory, boundary
from timing import REG, shapes

PITCH, H = 480, 3780
NX, NY = 409, 81
WIDTH, HEIGHT = 202080, 313740
X0, Y0 = 2880, 3780
PAIR = [(1, 14), (2, 7), (3, 6), (4, 5), (8, 13), (9, 12), (10, 11)]
TEMPLATE = ROOT / ".work/tt/tech/ihp-sg13cmos5l/def/tt_block_1x2_pgvdd.def"
LEFFIVE = CMOS / "lef" / "sg13cmos5l_stdcell.lef"
PREFIX = "sg13cmos5l_"


def check_template():
    if (
        hashlib.sha256(TEMPLATE.read_bytes()).hexdigest()
        != "255feefc136ef4ac5b8c48eb1cef635aa41a960822a036acfc02a3a8e94f7bf7"
    ):
        raise ValueError("TT block template changed")
    text = TEMPLATE.read_text()
    for i in range(NY):
        orient = "N" if i % 2 == 0 else "FS"
        if (
            f"ROW ROW_{i} CoreSite {X0} {Y0 + i * H} {orient} DO {NX} BY 1 STEP {PITCH} 0 ;"
            not in text
        ):
            raise ValueError("floorplan row")
    if f"DIEAREA ( 0 0 ) ( {WIDTH} {HEIGHT} ) ;" not in text:
        raise ValueError("die dimensions")
    pins = {
        name: (int(x), int(y))
        for name, x, y in re.findall(
            r"^    - (\S+) \+ NET .*?\+ PLACED \( (\d+) (\d+) \) N ;", text, re.M | re.S
        )
    }
    if len(pins) != 43:
        raise ValueError(f"wrong count of IOs {len(pins)}")
    return pins


def cname(cell):
    return cell["type"].replace("sg13g2_", PREFIX)


def groups(module):
    drivers = inventory(module)
    cells = module["cells"]
    assignment = {}
    for n in range(15):
        ffs, dut = boundary(module, drivers, n)
        for name in ffs | set(dut["cells"]):
            if name in assignment:
                raise ValueError("cross-lane cell")
            assignment[name] = n
    fanout = defaultdict(set)
    for name, c in cells.items():
        for p, (wire,) in c["connections"].items():
            if c["port_directions"][p] == "input":
                fanout[wire].add(name)
    exported = {
        w
        for port in module["ports"].values()
        if port["direction"] == "output"
        for w in port["bits"]
    }
    # Include only private input muxes and decoders. Shared logic stays central.
    while True:
        changes = 0
        for w, name in drivers.items():
            if name in assignment or w in exported or cells[name]["type"] == REG:
                continue
            uses = {assignment.get(n) for n in fanout[w]}
            if len(uses) == 1 and None not in uses:
                assignment[name] = uses.pop()
                changes += 1
        if not changes:
            break
    return {n: assignment.get(n, 15) for n in cells}


def widths(module):
    result = {}
    for n, c in module["cells"].items():
        w, h = shapes()[c["type"]]
        width = round(w * 1000 / PITCH)
        if abs(w * 1000 - width * PITCH) > 0.001 or h * 1000 != H:
            raise ValueError(n)
        result[n] = width
    return result


def totals(module):
    owner = groups(module)
    size = widths(module)
    return {g: sum(size[n] for n in owner if owner[n] == g) for g in range(16)}


def physical_net(module):
    """Insert named tie cells and a symmetric clock topology, no implicit supplies."""
    import copy

    m = copy.deepcopy(module)
    owner = groups(m)
    cells = m["cells"]
    counter = 100000

    def new():
        nonlocal counter
        counter += 1
        return counter

    def add(name, g, kind, pins, out):
        if name in cells:
            raise ValueError("duplicate instance")
        cells[name] = {
            "type": "sg13g2_" + kind,
            "connections": {p: [w] for p, w in pins.items()},
            "port_directions": {p: ("output" if p == out else "input") for p in pins},
        }
        owner[name] = g
        return pins[out]

    def tie(g, value):
        out = "L_HI" if value == "1" else "L_LO"
        return add(
            f"constant_{new()}",
            g,
            ("tiehi" if value == "1" else "tielo"),
            {out: new()},
            out,
        )

    roots = defaultdict(list)
    for n, c in list(cells.items()):
        for pin, con in c["connections"].items():
            if con[0] in ("1", "0"):
                con[0] = tie(owner[n], con[0])
        if c["type"] == REG:
            roots[owner[n]].append(n)
    for port in m["ports"].values():
        for i, w in enumerate(port["bits"]):
            if w in ("0", "1"):
                port["bits"][i] = tie(15, w)

    # One root, four branches of four regions and at most eight DFFs per leaf.
    def buff(n, g, w, strength):
        return add(n, g, f"buf_{strength}", {"A": w, "X": new()}, "X")

    (ck,) = m["ports"]["clk"]["bits"]
    root = buff("clock_root", 15, ck, 16)
    mid = [buff(f"clock_quadrant_{i}", 15, root, 8) for i in range(4)]
    for g, regs in sorted(roots.items()):
        trunk = buff(f"clock_lane_{g}", g, mid[g // 4], 8)
        for i, n in enumerate(sorted(regs)):
            if i % 8 == 0:
                leaf = buff(f"clock_leaf_{g}_{i // 8}", g, trunk, 4)
            if cells[n]["connections"]["CLK"] != [ck]:
                raise ValueError("clock source")
            cells[n]["connections"]["CLK"] = [leaf]
    return m, owner


def pin_rectangles():
    # The used cells expose their signal pins on M1. Reject other technologies.
    pins = {}
    for block in LEFFIVE.read_text().split("\nMACRO ")[1:]:
        name = block.split()[0]
        pins[name] = {}
        for p in block.split("\n  PIN ")[1:]:
            pin = p.split()[0]
            if pin in ("VDD", "VSS"):
                continue
            rect = (
                p.split("\n  END ")[0]
                .split("PORT")[-1]
                .split("LAYER Metal1 ;")[-1]
                .split("LAYER ")[0]
            )
            pins[name][pin] = [
                tuple(round(1000 * float(i)) for i in coords.split())
                for coords in re.findall(r"RECT ([0-9. -]+) ;", rect)
            ]
    return pins


def ports(module):
    return {
        f"{key}[{i}]" if len(port["bits"]) > 1 else key: w
        for key, port in module["ports"].items()
        for i, w in enumerate(port["bits"])
    }


def regions(swap):
    heights = [9, 10, 10, 11, 14, 14, 13]
    w = 162
    boxes = {0: (w, 0, NX - w, 13), 15: (w, 13, NX - w, NY)}
    y = 0
    for (i, j), h in zip(PAIR, heights, strict=True):
        if swap:
            i, j = j, i
        boxes[i] = (0, y, w, y + h)
        boxes[j] = (NX - w, NY - y - h, NX, NY - y)
        y += h
    if y != NY:
        raise ValueError("unallocated rows")
    return boxes


def place(m, owner, swap=False):
    """Partitioned barycentric ordering followed by discrete row legalization."""
    boxes = regions(swap)
    sizes = widths(m)
    cells = m["cells"]
    nets = defaultdict(list)
    for n in sorted(cells):
        for (w,) in cells[n]["connections"].values():
            nets[w].append(n)
    fixed = {}
    port_locations = check_template()
    for pin, w in ports(m).items():
        fixed[pin] = (
            (port_locations[pin][0] - X0) / PITCH,
            (port_locations[pin][1] - Y0) / H,
        )
        nets[w].append(pin)
    buckets = {g: [n for n in sorted(cells) if owner[n] == g] for g in boxes}
    current = dict(fixed)
    for g, names in buckets.items():
        a, b, c, d = boxes[g]
        if sum(sizes[n] for n in names) > (c - a) * (d - b):
            raise ValueError(f"region capacity {g}")
        for name in names:
            x, y = bytes.fromhex(hashlib.sha256(name.encode()).hexdigest()[:4])
            current[name] = (a + x * (c - a) / 255, b + y * (d - b) / 255)
    # Sort routes by the preceding barycentre in each direction. Density is
    # re-established every pass and the lowest HPWL legal iterate is retained.
    best = (float("inf"), None)
    initial = None
    for it in range(14):
        targets = defaultdict(lambda: [0.0, 0.0, 0.0])
        for wire, ns in nets.items():
            if len(ns) <= 1:
                continue
            weight = 1 / math.sqrt(len(ns))
            x = sum(current[i][0] for i in ns) / len(ns)
            y = sum(current[i][1] for i in ns) / len(ns)
            for n in ns:
                dest = targets[n]
                dest[0] += weight * x
                dest[1] += weight * y
                dest[2] += weight
        wanted = {}
        for n in cells:
            x, y, z = targets[n]
            a, b = current[n]
            wanted[n] = (
                (x / z * 0.74 + a * 0.26, y / z * 0.74 + b * 0.26) if z else (a, b)
            )
        legal = {}
        for g, names in buckets.items():
            l, b, r, t = boxes[g]
            row_cells = {y: [] for y in range(b, t)}
            used = {y: 0 for y in row_cells}
            mean_width = sum(sizes[n] for n in names) / (t - b)
            order = sorted(names, key=lambda n: (wanted[n][1], n))
            offset = 0
            for n in order:
                goal = b + (offset + sizes[n] / 2) / mean_width - 0.5
                offset += sizes[n]
                y = min(
                    (y for y in row_cells if used[y] + sizes[n] <= r - l),
                    key=lambda j: (
                        abs(j - goal)
                        + max(0, used[j] + sizes[n] - mean_width) / mean_width * 6
                    ),
                )
                row_cells[y].append(n)
                used[y] += sizes[n]
            for y, line in row_cells.items():
                taken = 0
                for n in sorted(line, key=lambda name: (wanted[name][0], name)):
                    w = sizes[n]
                    padding = round((r - l - used[y]) * (taken + w / 2) / used[y])
                    x = l + taken + padding
                    legal[n] = (x, y)
                    current[n] = (x + w / 2, y + 0.5)
                    taken += w
        hpwl = 0.0
        for ns in nets.values():
            x, y = zip(*(current[n] for n in ns))
            hpwl += PITCH * (max(x) - min(x)) + H * (max(y) - min(y))
        if initial is None:
            initial = hpwl
        if hpwl < best[0]:
            best = hpwl, legal
    locations = best[1]
    occupied = set()
    if set(locations) != set(cells):
        raise ValueError("unplaced cells")
    for n, (x, y) in locations.items():
        l, b, r, t = boxes[owner[n]]
        if not (l <= x and x + sizes[n] <= r and b <= y < t):
            raise ValueError("outside region")
        for column in range(x, x + sizes[n]):
            if (column, y) in occupied:
                raise ValueError("overlap")
            occupied.add((column, y))
    return locations, dict(
        label="swapped" if swap else "paired",
        cells=len(cells),
        occupancy=round(len(occupied) / (NX * NY), 6),
        used_sites=len(occupied),
        available_sites=NX * NY,
        estimated_center_hpwl_um=round(best[0] / 1000, 2),
        initial_center_hpwl_um=round(initial / 1000, 2),
        groups=boxes,
    )


def save(m, owner, loc, stats):
    sizes = widths(m)
    names = {n: f"I{i:04d}" for i, n in enumerate(sorted(m["cells"]))}
    instances = {}
    for n, (x, y) in sorted(loc.items()):
        c = m["cells"][n]
        instances[names[n]] = dict(
            type=cname(c),
            owner=owner[n],
            x=X0 + x * PITCH,
            y=Y0 + y * H,
            w=sizes[n] * PITCH,
            flip=y % 2,
            pins={k: v[0] for k, v in c["connections"].items()},
        )
    io = ports(m)
    allnets = defaultdict(list)
    for name, c in instances.items():
        for p, w in c["pins"].items():
            allnets[w].append((name, p))
    if len(set(io.values())) != 43:
        raise ValueError("not all unused outputs tied separately")
    netnames = {w: k for k, w in io.items()}
    for name, w in io.items():
        allnets[w].append(("PIN", name))

    def netname(w):
        return netnames.get(w, "n" + str(w))

    template = TEMPLATE.read_text()
    parts = [
        template.split("COMPONENTS 0 ;")[0].replace(
            "tt_um_template", "sv1_placement_study"
        )
    ]
    parts.append(f"COMPONENTS {len(instances)} ;")
    for name, c in instances.items():
        orient = "FS" if c["flip"] else "N"
        parts.append(f"- {name} {c['type']} + PLACED ( {c['x']} {c['y']} ) {orient} ;")
    parts.extend(
        [
            "END COMPONENTS",
            "PINS 43 ;"
            + template.split("PINS 43 ;")[1].split("END PINS")[0]
            + "END PINS",
            f"NETS {len(allnets)} ;",
        ]
    )
    for w, connections in sorted(allnets.items()):
        if len(connections) < 2:
            raise ValueError(f"dangling {w}")
        parts.append(
            "- "
            + netname(w)
            + " "
            + " ".join(f"( {n} {p} )" for n, p in connections)
            + " ;"
        )
    parts.extend(["END NETS", "END DESIGN", ""])
    target = CHIP / stats["label"]
    target.mkdir(parents=True, exist_ok=True)
    (target / "placed.def").write_text("\n".join(parts))
    payload = dict(stats=stats, instances=instances, io=io, names=names)
    (target / "design.json").write_text(json.dumps(payload, sort_keys=True) + "\n")
    print(stats, flush=True)


def main():
    verify()
    m, owner = physical_net(standard_cells())
    for swapped in (False, True):
        loc, stats = place(m, owner, swapped)
        save(m, owner, loc, stats)


if __name__ == "__main__":
    main()
