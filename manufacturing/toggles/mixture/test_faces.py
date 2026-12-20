"""Small exact networks, adverse corners and damaged traces."""

import copy
import gzip
import itertools
import json
import unittest
from fractions import Fraction as Q
from pathlib import Path
from tempfile import TemporaryDirectory

from . import component as core
from . import inspect_faces as read

LAUNCHES = ((1, -1), (0, 1), (-1, 0))
SYSTEM = {
    "vertices": [2, 3],
    "pins": [0, 1],
    "branches": [
        [-1, 2, 5, 7],
        [-1, 3, 2, 4],
        [0, 2, 3, 5],
        [1, 3, 7, 6],
        [2, 3, 4, 4],
    ],
    "gram": [[2, -1], [-1, 2]],
    "launches": {"44": [1, -1]},
}


def exact(q, d, k, choices):
    """Closed-form two-node determinant. No matrix or graph solver."""

    def score(side):
        a, b, x, y, z = (
            row[side] * (q + v)
            for row, v in zip(SYSTEM["branches"], choices, strict=True)
        )
        i, j = a + x + z, b + y + z
        det = i * j - z * z

        def launch(u, v):
            s = Q(j * x * u + z * y * v, det)
            t = Q(z * x * u + i * y * v, det)
            return (
                a * s * s
                + b * t * t
                + x * (u - s) ** 2
                + y * (v - t) ** 2
                + z * (s - t) ** 2
            )

        return sum(launch(*word) for word in LAUNCHES) + k * launch(1, -1)

    return ((40000 - d) * score(3) - (40000 + d) * score(2)) * 10**24


class Verification(unittest.TestCase):
    def test_rational_cube(self):
        item = core.Component(SYSTEM)
        cases = list(itertools.product((-1, 0, 1), repeat=5))
        cases.extend(((0, Q(1, 3), -1, Q(-3, 5), 1), (Q(-1, 2),) * 5))
        for j in range(5):
            for base in tuple(cases[-2:]):
                cases.extend(
                    tuple(u if i != j else v for i, u in enumerate(base))
                    for v in (-1, 1)
                )
        for q, d, k in ((3, 2, 7), (100, 0, 1)):
            low, high, witness, fixed, trace = item.minimize(q, d, 44, k)
            self.assertEqual(
                (low, high, list(witness), fixed),
                read.panel_claim(SYSTEM, trace, q, d, k, 44, {}),
            )
            values = [(exact(q, d, k, s), s) for s in cases]
            self.assertLessEqual(low, min(values)[0])
            self.assertLessEqual(exact(q, d, k, witness), high)
            # The retained face must still contain a minimizer on this grid,
            # which contains every endpoint of every initially free axis.
            signs = read.unpack(trace[-1][1])
            self.assertEqual(
                min(values[:243])[0],
                min(
                    v
                    for v, s in values[:243]
                    if all(not y or x == y for x, y in zip(s, signs, strict=True))
                ),
            )
        self.assertGreater(fixed, 0)

    def test_forged_fixing(self):
        item = core.Component(SYSTEM)
        trace = item.minimize(100, 0, 44, 1)[-1]
        first, fixed = trace[0]
        broken = copy.deepcopy(trace)
        broken[0] = (first, fixed.translate(str.maketrans("+-", "-+")))
        self.assertTrue(set(fixed) - {"."})
        self.assertRaises(
            ValueError, read.panel_claim, SYSTEM, broken, 100, 0, 1, 44, {}
        )
        self.assertRaises(ValueError, read.unpack, "+*.-")
        self.assertRaises(ValueError, read.panel_claim, SYSTEM, [], 100, 0, 1, 44, {})

    def test_zero_missing_and_singular(self):
        self.assertRaises(ValueError, core.solve, [[1, -1], [-1, 1]], [[0], [0]])
        self.assertEqual(core.solve([[2, -1], [-1, 2]], [[1], [0]]), (3, [[2], [1]]))
        bad = copy.deepcopy(SYSTEM)
        bad["branches"][2][2] = 0
        item = core.Component(bad)
        test = item.minimize(100, 1, 44, 6)
        self.assertEqual(
            (test[0], test[1], list(test[2]), test[3]),
            read.panel_claim(bad, test[-1], 100, 1, 6, 44, {}),
        )
        blank = copy.deepcopy(SYSTEM)
        blank["gram"] = [[0, 0], [0, 0]]
        self.assertEqual(core.Component(blank).minimize(100, 1, 44, 0)[:2], (0, 0))

    def test_omitted_case_with_new_digests(self):
        mode = "mixed"
        parent, _ = read.prior(mode, read.HERE)
        basis, _ = read.load(read.HERE / "mixed-moments.json")
        receipt, _ = read.load(read.HERE / "mixed-turnover.json")
        trace, _ = read.load(read.HERE / "mixed-faces.json.gz", True)
        self.assertEqual(parent["conditions"][2]["open_integers"], 237)
        parent["conditions"][2]["open_integers"] = 0
        removed = receipt["correction"].pop(1)
        self.assertEqual(
            (removed["common_ppm"], removed["differential_ppm"]), (10000, 0)
        )
        del trace[2:4]

        def encode(doc):
            return (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode()

        receipt["original"] = basis["parent"] = read.sha(encode(parent))
        receipt["moments"] = read.sha(encode(basis))
        receipt["certificate"] = read.sha(encode(trace))
        with TemporaryDirectory(ignore_cleanup_errors=True) as root:
            tmp = Path(root)
            for suffix, doc in [
                ("", parent),
                ("-moments", basis),
                ("-turnover", receipt),
            ]:
                (tmp / ("mixed" + suffix + ".json")).write_bytes(encode(doc))
            (tmp / "mixed-faces.json.gz").write_bytes(
                gzip.compress(encode(trace), mtime=0)
            )
            with self.assertRaisesRegex(ValueError, "different parent workload"):
                read.audit(mode, tmp)

    def test_actual_corruptions(self):
        mode = "swapped"
        moment, _ = read.load(read.HERE / (mode + "-moments.json"))
        reference, _ = read.load(read.HERE / (mode + "-edges.json.gz"), True)
        n = moment["components"][0]
        word_set = set(map(int, n["launches"]))
        active = next(k for k in moment["components"] if k["pins"])
        active["gram"][0][0] += 1
        with self.assertRaisesRegex(ValueError, "gram entry"):
            read.verify_graph(mode, moment, reference["edges"], word_set)
        active["gram"][0][0] -= 1
        active["branches"][0][2] += 1
        with self.assertRaisesRegex(ValueError, "edge mismatch"):
            read.verify_graph(mode, moment, reference["edges"], word_set)


if __name__ == "__main__":
    unittest.main()
