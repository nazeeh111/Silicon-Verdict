"""Passive four-metal RC networks in ohms, fF and integer layout nm.

Rectilinear union via orthogonal slices. Use the vertices of each elementary
rectangle as the electrical unknowns. Nothing is connected across layers
except through an individual via cut.
"""

import math
import re
from collections import Counter, defaultdict
from itertools import pairwise

from manufacturing.records import require

from . import geometry as geo
from . import references

# resistance per square, pF/µm² and pF/µm. Independently checked from the
# historical LEF by verify(). No environmental scaling is inferred.
LAYERS = {
    8: (0.135, 3.49e-5, 3.16e-5),
    10: (0.103, 1.81e-5, 4.47e-5),
    30: (0.103, 1.20e-5, 4.48e-5),
    50: (0.103, 8.94e-6, 4.50e-5),
}
VIA_OHMS = 20


def verify():
    tech = references.oldtech().read_text()
    for i, layer in enumerate(geo.METALS, 1):
        segment = tech.split(f"\nLAYER Metal{i}\n")[1].split(f"\nEND Metal{i}")[0]
        coeffs = []
        for expr in ["RESISTANCE RPERSQ", "CAPACITANCE +CPERSQDIST", "EDGECAPACITANCE"]:
            (token,) = re.findall(r"(?m)^ +" + expr + r"\s+([0-9.E+-]+)\s*;", segment)
            coeffs.append(float(token))
        require(tuple(coeffs) == LAYERS[layer], "wire coefficients")
        if i < 4:
            part = tech.split(f"\nLAYER Via{i}\n")[1].split(f"\nEND Via{i}")[0]
            require(
                re.findall(r"(?m)^ +RESISTANCE\s+([0-9.E+-]+)\s*;", part) == ["20"],
                "via resistance",
            )


def boundary(ring):
    x, y = zip(*ring)
    return min(x), min(y), max(x), max(y)


def clusters(rings):
    """All overlapping or touching boxes share a conforming grid."""
    bounds = list(map(boundary, rings))
    todo = set(range(len(rings)))
    while todo:
        pending = [min(todo)]
        todo.remove(pending[0])
        group = []
        while pending:
            k = pending.pop()
            group.append(rings[k])
            a, b, c, d = bounds[k]
            for j in sorted(todo):
                x, y, u, v = bounds[j]
                if a <= u and b <= v and x <= c and y <= d:
                    pending.append(j)
                    todo.remove(j)
        yield group


def cut(points, limit):
    ordered = sorted(set(points))
    require(len(ordered) > 1 and limit >= 1, "mesh pitch")
    grid = [ordered[0]]
    for start, end in pairwise(ordered):
        n = (end - start + limit - 1) // limit
        grid.extend(start + i * (end - start) // n for i in range(1, n + 1))
    return grid


def rectangles(rings, points, pitch):
    """Boolean union, including physical overlap of transformed pin polygons."""
    coords = [p for ring in rings for p in ring]
    x0, y0, x1, y1 = boundary(coords)
    contacts = [(x, y) for x, y in points if x0 <= x <= x1 and y0 <= y <= y1]
    xs, ys = [cut(row, pitch) for row in zip(*(coords + contacts))]
    grid = {y: j for j, y in enumerate(ys)}
    horizontal = [
        [(min(x, u), max(x, u), y) for (x, y), (u, v) in geo.segments(ring) if y == v]
        for ring in rings
    ]
    for a, b in pairwise(xs):
        cells = set()
        for edges in horizontal:
            spans = sorted(y for x, u, y in edges if x <= a and b <= u)
            require(len(spans) % 2 == 0, "odd boundary")
            for bot, top in zip(spans[::2], spans[1::2], strict=True):
                cells.update(range(grid[bot], grid[top]))
        for j in sorted(cells):
            yield a, ys[j], b, ys[j + 1]


def connected(graph):
    require(bool(graph), "edgeless conductor")
    links = defaultdict(list)
    for x, y in graph:
        links[x].append(y)
        links[y].append(x)
    start = next(iter(links))
    todo = [start]
    seen = {start}
    while todo:
        for y in links[todo.pop()]:
            if y not in seen:
                todo.append(y)
                seen.add(y)
    require(len(seen) == len(links), "disconnected metal or via")
    return seen


class Sheet:
    def __init__(self, network, pitch):
        self.pins = network.pins
        self.fields = {}
        self.g = Counter()
        self.c = Counter()
        self.pitch = pitch
        targets = defaultdict(set)
        for k, x, y in self.pins.values():
            targets[k].add((x, y))
        for v, x, y in network.vias:
            for layer in geo.VIAS[v]:
                targets[layer].add((x, y))
        for layer, rings in sorted(network.rings.items()):
            for group in clusters(rings):
                self.add(layer, rectangles(group, targets[layer], pitch))
        for v, x, y in network.vias:
            a, b = [(k, x, y) for k in geo.VIAS[v]]
            require(a in self.c and b in self.c, "via is not enclosed")
            self.g[a, b] += 1 / VIA_OHMS
        nodes = connected(self.g)
        require(
            nodes == self.c.keys() and set(self.pins.values()) <= nodes, "open terminal"
        )
        require(min(self.g.values()) > 0 and min(self.c.values()) > 0, "nonpassive RC")
        self.vias = len(network.vias)
        self.loss = {k: network.area[k] - v[0] for k, v in self.fields.items()}
        require(min(self.loss.values()) >= 0, "increased area after union")
        cap = sum(
            a * LAYERS[k][1] / 1000 + p * LAYERS[k][2]
            for k, (a, p) in self.fields.items()
        )
        require(abs(cap - self.total()) < 1e-8, "charge balance")
        self.index = {k: i for i, k in enumerate(sorted(nodes))}

    def add(self, k, rects):
        sheet, area_cost, edge_cost = LAYERS[k]
        sides = Counter()
        area = length = 0
        for x, y, u, v in rects:
            w, h = u - x, v - y
            area += w * h
            a, b, c, d = (k, x, y), (k, u, y), (k, x, v), (k, u, v)
            for node in (a, b, c, d):
                self.c[node] += w * h * area_cost / 4000
            for pair in ((a, b), (c, d)):
                self.g[pair] += h / (2 * w * sheet)
                sides[pair] += 1
            for pair in ((a, c), (b, d)):
                self.g[pair] += w / (2 * h * sheet)
                sides[pair] += 1
        require(sides and set(sides.values()) <= {1, 2}, "duplicate or empty sheet")
        for (a, b), n in sides.items():
            if n == 1:
                size = abs(a[1] - b[1]) + abs(a[2] - b[2])
                length += size
                for node in (a, b):
                    self.c[node] += size * edge_cost / 2
        self.fields.setdefault(k, [0, 0])
        self.fields[k][0] += area
        self.fields[k][1] += length

    def total(self):
        return math.fsum(self.c.values())

    def summary(self):
        return {
            "nodes": len(self.c),
            "resistors": len(self.g),
            "vias": self.vias,
            "area_nm2_perimeter_nm": {str(k): v for k, v in self.fields.items()},
            "removed_overlap_nm2": {str(k): v for k, v in self.loss.items()},
            "capacitance_af": round(self.total() * 1000),
            "terminals": len(self.pins),
        }


def panel(pitch):
    return {k: Sheet(net, pitch) for k, net in geo.assemblies(*geo.read()).items()}
