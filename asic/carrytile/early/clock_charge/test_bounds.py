"""Independent checks of port reduction and the conditioned voltage interval."""

import itertools
import random
import unittest
from fractions import Fraction as Q

from . import bounds as b
from . import extract


def grid_max(t, r):
    # A vertex of the unit box sliced by one equality has at most one
    # coordinate away from a face. Include all faces when the row is zero.
    n = len(t)
    if not any(r):
        return sum(map(abs, t))
    best = Q(0)
    for i in range(n):
        if not r[i]:
            continue
        for signs in itertools.product((-1, 1), repeat=n - 1):
            v = list(signs)
            v.insert(i, 0)
            v[i] = -Q(sum(x * y for x, y in zip(v, r, strict=True)), r[i])
            if abs(v[i]) <= 1:
                best = max(best, sum(x * y for x, y in zip(v, t, strict=True)))
    return best


def solve(edges, internal, clamps):
    # Direct Dirichlet solve. Use row operations, never eliminate capacitors.
    matrix = []
    for u in internal:
        q = {}
        for (a, d), c in edges.items():
            if u in (a, d):
                q[a if u == d else d] = c
        row = [sum(q.values()) if u == v else -q.get(v, 0) for v in internal]
        rhs = sum(q.get(k, 0) * val for k, val in clamps.items())
        matrix.append(list(map(Q, [*row, rhs])))
    for i in range(len(matrix)):
        scale = matrix[i][i]
        matrix[i] = [w / scale for w in matrix[i]]
        for j in range(len(matrix)):
            if j != i:
                coeff = matrix[j][i]
                matrix[j] = [
                    a - coeff * d for a, d in zip(matrix[j], matrix[i], strict=True)
                ]
    voltages = clamps | {
        name: row[-1] for name, row in zip(internal, matrix, strict=True)
    }
    charge = {}
    for x in clamps:
        charge[x] = sum(
            c * (voltages[x] - voltages[d if a == x else a])
            for (a, d), c in edges.items()
            if x in (a, d)
        )
    return charge


class Arithmetic(unittest.TestCase):
    def test_conditional_extrema_against_all_box_vertices(self):
        rng = random.Random(581104)
        for _ in range(250):
            n = rng.randint(1, 7)
            t = [rng.randint(-7, 7) for _ in range(n)]
            a = [rng.randint(-6, 6) for _ in range(n)]
            target = dict(enumerate(t))
            pin = dict(enumerate(a))
            radius, scale, point = b.radius(target, pin)
            self.assertEqual(radius, grid_max(t, a))
            b.verify(target, pin, radius, scale, point)
            self.assertEqual(
                radius, b.radius(target, {i: -3 * v for i, v in pin.items()})[0]
            )

    def test_signs_and_ties(self):
        self.assertEqual(
            [b.classify(n, 2) for n in range(-3, 4)],
            [
                "negative",
                "nonpositive",
                "both",
                "both",
                "both",
                "nonnegative",
                "positive",
            ],
        )
        self.assertEqual(b.classify(0, 0), "zero")
        self.assertEqual(b.display(Q(-1, 3), -1), "-0.000000001")
        self.assertEqual(b.display(Q(-1, 3), 1), "0.000000000")
        t = {0: 1, 1: 2, 2: -4}
        r = {0: 2, 1: 4, 2: 1}
        rad, s, v = b.radius(t, r)
        self.assertEqual(b.dot(v, r), 0)
        with self.assertRaisesRegex(ValueError, "voltage"):
            b.verify(t, r, rad, s, v | {0: 2})
        with self.assertRaisesRegex(ValueError, "dual"):
            b.verify(t, r, rad, s + 1, v)
        with self.assertRaisesRegex(ValueError, "pin"):
            b.verify(t, r, rad, s, {2: 1})

    def test_network_against_linear_solve(self):
        rng = random.Random(2471)
        for trial in range(100):
            contacts = ["a", "b", "c", "d"]
            passive = [str(i) for i in range(1, 1 + trial % 6)]
            edges = {
                edge: rng.randrange(12)
                for edge in itertools.combinations(sorted(contacts + passive), 2)
            }
            for k in contacts[1:]:
                edges["a", k] = rng.randrange(1, 6)
            for k in passive:
                edges[k, "a"] = rng.randrange(1, 8)
            active = set(contacts[:2])
            effective = extract.eliminate(edges, passive, active)
            for source in contacts:
                voltages = {key: int(key == source) for key in contacts}
                direct = solve(edges, passive, voltages)
                for contact in active:
                    reduced = sum(
                        v * (voltages[contact] - voltages[y])
                        for y, v in effective[contact].items()
                    )
                    self.assertEqual(direct[contact], reduced, (trial, source, contact))
        with self.assertRaisesRegex(ValueError, "passive"):
            extract.eliminate({("a", "b"): -1}, set(), {"a"})

    def test_compression_retains_shared_variables(self):
        data = extract.compress(
            {
                "clk": {"VGND": 7, "ctrl": 2, "x": 5, "y": 5},
                "leaf": {"ctrl": 1, "x": -3, "y": -3, "z": 9},
            },
            {"ctrl": True},
        )
        centers, cols = b.read_model(data, {"clk": {}, "leaf": {}})
        self.assertEqual(centers, {"clk": 21, "leaf": 5})
        self.assertEqual(data["moving"], 3)
        self.assertEqual(b.radius(cols["leaf"], cols["clk"])[0], 9)
        self.assertEqual(b.radius(b.combine(cols, cols), cols["clk"])[0], 9)

    def test_no_cross_branch_cycle_or_duplicate_receiver(self):
        table = {
            "clk": {"parent": None, "sinks": [], "loads": []},
            "leaf": {"parent": "clk", "sinks": list(range(142)), "loads": []},
        }
        self.assertEqual(b.validate_tree(table), 0)
        table["leaf"]["parent"] = "leaf"
        with self.assertRaisesRegex(ValueError, "cycle"):
            b.validate_tree(table)
        table["leaf"]["parent"] = "clk"
        table["leaf"]["sinks"][0] = 1
        with self.assertRaisesRegex(ValueError, "coverage"):
            b.validate_tree(table)


if __name__ == "__main__":
    unittest.main()
