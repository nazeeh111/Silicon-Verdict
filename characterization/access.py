"""Convert legal rows to track terminals and a fixed, conservative supply reservation."""

from collections import Counter, defaultdict
import json
import re
import sys
from layout import CHIP, check_template, H, PITCH, LEFFIVE, pin_rectangles

DY = 420
XMAX, YMAX = 420, 746
STRIPES = (21, 31, 125, 135, 229, 239, 333, 343)
# Width 2100 nm, pitch 49.92 um. Pair centres 4800 nm apart.


def metal1():
    obs = {}
    for block in LEFFIVE.read_text().split("\nMACRO ")[1:]:
        name = block.split()[0]
        poly = defaultdict(list)
        for index, s in enumerate(re.split(r"\n  (?:PIN |OBS)", block)[1:]):
            pin = s.split()[0] if not s.startswith("\n") else "_"
            for piece in re.findall(
                r"^ +LAYER Metal1 ;\s*\n((?: +RECT [^;]+;\s*\n)+)", s, re.M
            ):
                poly[pin].extend(
                    tuple(round(float(i) * 1000) for i in line.split())
                    for line in re.findall(r"RECT ([^;]+);", piece)
                )
        obs[name] = poly
    return obs


def overlaps(a, b, d):
    return a[0] < b[2] + d and b[0] < a[2] + d and a[1] < b[3] + d and b[1] < a[3] + d


def access_points(cells):
    pins = pin_rectangles()
    obstacles = metal1()
    usage = defaultdict(set)
    points = {}
    for c in cells.values():
        usage[c["type"]].update(c["pins"])
    for name, names in sorted(usage.items()):
        points[name] = {}
        for pin in sorted(names):
            other = [
                r for k, rects in obstacles[name].items() if k != pin for r in rects
            ]
            options = []
            for a, b, r, t in pins[name][pin]:
                for x in range(max(PITCH, a // PITCH * PITCH), r + PITCH, PITCH):
                    if not a + 45 <= x <= r - 45:
                        continue
                    for track in range(1, 9):
                        y = track * DY
                        if not b - 100 <= y <= t + 100:
                            continue
                        for dx, dy in [(105, 145), (145, 105)]:
                            center = round((b + t) / 10) * 5
                            lo, hi = (
                                (b + dy, t - dy)
                                if t - b >= 2 * dy
                                else (center, center)
                            )
                            cy = min(y + 150, max(y - 150, min(hi, max(lo, y))))
                            if not b + 45 <= cy <= t - 45:
                                continue
                            cx = min(x + 30, max(x - 30, min(r - dx, max(a + dx, x))))
                            low = cx - dx, cy - dy, cx + dx, cy + dy
                            if any(overlaps(low, q, 180) for q in other):
                                continue
                            err = sum(
                                max(e, 0)
                                for e in (
                                    a - low[0],
                                    b - low[1],
                                    low[2] - r,
                                    low[3] - t,
                                )
                            )
                            options.append(
                                (
                                    err,
                                    abs(cx - x),
                                    abs(cy - y),
                                    abs(2 * x - a - r),
                                    x,
                                    y,
                                    cx,
                                    cy,
                                    dx,
                                    dy,
                                )
                            )
            if not options:
                raise ValueError(("no access", name, pin, pins[name][pin]))
            points[name][pin] = min(options)
    return points


def export(target):
    d = CHIP / target
    design = json.loads((d / "design.json").read_text())
    inst = design["instances"]
    library = access_points(inst)
    terminals = defaultdict(list)
    via1 = []
    occupied = {}
    patches = Counter()
    for i, c in inst.items():
        for pin, w in c["pins"].items():
            err, _, _, _, x, y, cx, cy, dx, dy = library[c["type"]][pin]
            if c["flip"]:
                y, cy = H - y, H - cy
            x += c["x"]
            y += c["y"]
            cy += c["y"]
            if x % PITCH or y % DY:
                raise ValueError("off-grid")
            ix, iy = x // PITCH, y // DY
            for offset in (-1, 0, 1):
                prev = occupied.get((ix, iy + offset))
                if prev and prev != w:
                    raise ValueError(("incompatible pins", i, pin, w, ix, iy, prev))
            occupied[ix, iy] = w
            terminals[w].append([ix, iy, 2, i, pin])
            via1.append([w, cx + c["x"], cy, dx, dy])
            if err:
                patches[f"{c['type']}/{pin}"] += 1
    for pin, (x, y) in check_template().items():
        if x % PITCH:
            raise ValueError("off-grid IO")
        terminals[design["io"][pin]].append([x // PITCH, round(y / DY), 4, "PIN", pin])
    # VSS at the foot of row 0, VDD above. A via pair links each continuous
    # horizontal rail to all four same-polarity M4 straps.
    fixed = set()
    supplies = []
    for j, sx in enumerate(STRIPES):
        for x in range(sx - 2, sx + 3):
            for y in range(6, 741):
                fixed.add((x, y, 4))
        for line in range(1, 83):
            if line % 2 != j % 2:
                continue
            y = line * 9
            # Each stack is 0.19 x 0.19. Span two tracks under each strap.
            choices = []
            for dx in (0, -1, 1):
                a, b = sx - 1 + dx, sx + 1 + dx
                if any(
                    (x, y + k) in occupied for x in range(a, b + 1) for k in (-1, 0, 1)
                ):
                    continue
                choices.append((a, b))
            if not choices:
                raise ValueError(("supply", sx, y))
            a, b = choices[0]
            supplies.append([j % 2, sx, y, a, b])
            for x in range(a, b + 1):
                for k in (-1, 0, 1):
                    fixed.add((x, y + k, 2))
            for x in range(a - 1, b + 2):
                fixed.add((x, y, 3))
    records = {
        "terminals": terminals,
        "contacts": via1,
        "supplies": supplies,
        "patches": patches,
    }
    (d / "pins.json").write_text(json.dumps(records, sort_keys=True) + "\n")
    with (d / "tracks.in").open("w") as f:
        print(len(fixed), len(terminals), file=f)
        for point in sorted(fixed):
            print(*point, file=f)
        for net, pins in sorted(terminals.items()):
            print(net, len(pins), file=f)
            for p in pins:
                print(*p[:3], file=f)
    print(target, len(occupied), len(terminals), len(supplies), dict(patches))


if __name__ == "__main__":
    for label in sys.argv[1:] or ["paired", "swapped"]:
        export(label)
