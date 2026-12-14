"""Analytical checks of contact placement, networks, area and passive time units."""

import unittest
from collections import Counter
from types import SimpleNamespace

from . import geometry as geo
from . import moment as m
from . import surface as s


def box(x, y, u, v):
    return [(x, y), (x, v), (u, v), (u, y)]


def network(*rings):
    area = sum(geo.measure(t)[0] for t in rings)
    return SimpleNamespace(rings={8: list(rings)}, pins={}, vias=[], area={8: area})


class Wires(unittest.TestCase):
    def test_layers_against_inventory(self):
        d, rows, g = geo.read()
        self.assertEqual(len(d["placed"]), 40)
        self.assertEqual(len(g), 64)
        self.assertEqual(sum(len(v) for v in g.values()), 182)
        nets = geo.assemblies(d, rows, g)
        self.assertEqual(len(nets), 59)
        self.assertEqual(len(nets["pad"].vias), 35)
        first = rows["leaf"]["layers"]["10"]
        self.assertEqual(first, [4591900, 46710, 3])
        first[1] = 47110
        self.assertRaises(ValueError, geo.audit, g["leaf"], rows["leaf"])

    def test_overlaps_seams_and_vias(self):
        for start in (900, 1000):
            unit = network(box(0, 0, 1000, 400), box(start, 0, 1800, 400))
            for pitch in (113, 1000, 5000):
                grid = s.Sheet(unit, pitch)
                self.assertEqual(grid.fields[8], [720000, 4400])
                self.assertEqual(grid.loss[8], (1000 - start) * 400)
                self.assertAlmostEqual(grid.total(), 0.72 * 0.0349 + 4.4 * 0.0316, 12)
        unit = network(box(0, 0, 100, 200), box(210, 0, 320, 200))
        self.assertRaises(ValueError, s.Sheet, unit, 200)
        unit = network(box(0, 0, 400, 400))
        unit.vias = [(19, 100, 200)]
        self.assertRaisesRegex(ValueError, "not enclosed", s.Sheet, unit, 500)
        unit.rings[10] = [box(50, 0, 250, 400)]
        unit.area[10] = 80000
        mesh = s.Sheet(unit, 500)
        self.assertEqual(mesh.g[(8, 100, 200), (10, 100, 200)], 1 / 20)
        unit.pins = {"in": (10, 700, 200)}
        self.assertRaises(ValueError, s.Sheet, unit, 500)

    def test_rectangular_strip(self):
        """Tie the entire left edge and right edge respectively.

        An axial potential solves the mesh exactly. The capacitance is
        symmetric, so its first moment at the end is R(Cwire/2 + Cload).
        """
        length, width = 2_400_000, 200
        for pitch in (80000, 40000, 20000, 10000):
            net = network(box(0, 0, length, width))
            mesh = s.Sheet(net, pitch)

            def contact(k):
                l, x, _y = k
                return (l, x, 0) if x in (0, length) else k

            cap = Counter()
            conductance = Counter()
            for k, c in mesh.c.items():
                cap[contact(k)] += c
            for (i, j), g in mesh.g.items():
                u, v = contact(i), contact(j)
                if u != v:
                    conductance[min(u, v), max(u, v)] += g
            lumped = SimpleNamespace(
                g=conductance, c=cap, index={k: i for i, k in enumerate(cap)}
            )
            root, end = (8, 0, 0), (8, length, 0)
            for added in (0, 50):
                result, residual = m.solve(lumped, root, {end: added})
                expected = (0.135 * length / width) * (mesh.total() / 2 + added)
                self.assertAlmostEqual(result[end], expected, delta=expected * 1.0e-7)
                self.assertLess(residual, 1.0e-5)

    def test_floating_and_mismatched_port(self):
        shape = network(box(0, 0, 1000, 200))
        short = s.Sheet(shape, 10000)
        pin = (8, 1000, 0)
        shape.pins = {"out": pin}
        longer = s.Sheet(shape, 100)
        for grid in (short, longer):
            base = m.solve(grid, (8, 0, 0), {})[0][pin]
            loaded = m.solve(grid, (8, 0, 0), {pin: 32})[0][pin]
            self.assertGreater(loaded, base)
        m.choices()
