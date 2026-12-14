"""Independent truth-table, scheduling, wiring and stimulus controls."""

import gzip
import itertools
import json
import unittest

from benchmark.product.truth import MASK
from characterization.library import CMOS

from . import chains, feasibility, integrated, net, preflight, projection


class Booleans(unittest.TestCase):
    def test_exhaustive(self):
        # All combinations of fixed and unresolved side inputs,
        # including all pin positions and all assignments of unresolved pins.
        for logical, n in (
            (lambda a, b: a ^ b, 2),
            (lambda a, b: a & b, 2),
            (lambda a, b, c: 1 - ((a & b) | c), 3),
            (lambda a, b, c: a if c else b, 3),
            (lambda a, b, c, d: 1 - ((a & b) | (c & d)), 4),
        ):
            for axis in range(n):
                others = [i for i in range(n) if i != axis]

                def response(vals, axis=axis, logical=logical):
                    def trial(x):
                        args = list(vals)
                        args.insert(axis, x)
                        return logical(*args)

                    return (trial(0), trial(1))

                combinations = list(itertools.product((0, 1), repeat=n - 1))
                schedule = [
                    (tuple(zip(others, vals, strict=True)), response(vals))
                    for vals in combinations
                ]
                for given in itertools.product((0, 1, None), repeat=n - 1):
                    cols = {
                        p: (v or 0, v or 0, int(v is not None))
                        for p, v in zip(others, given, strict=True)
                    }
                    options = [(0, 1) if v is None else (v,) for v in given]
                    answers = {response(t) for t in itertools.product(*options)}
                    ok = answers in ({(0, 1)}, {(1, 0)})
                    self.assertEqual(projection.influence(schedule, cols, 1), int(ok))
                    if n == 2:
                        self.assertEqual(
                            ok,
                            given[0] is not None
                            and response(given) in ((0, 1), (1, 0)),
                        )

    def test_draw(self):
        original = [0, 1, 5, 7, 29, 69, 670, 1025, 32768, 65535]
        mask = sum(1 << i for i in original)
        self.assertEqual(
            [chains.locate(mask, i) for i in range(len(original))], original
        )
        self.assertRaises(ValueError, chains.locate, mask, 10)
        self.assertRaises(ValueError, chains.locate, MASK + 1, 0)
        self.assertEqual(chains.draw("a|b", []), [])
        n = chains.draw("a|b", [(0, 0, 0), (2, 6, mask)], 18)
        self.assertEqual(len(n), 10)
        self.assertEqual([original[r["rank"]] for r in n], [r["u"] for r in n])
        self.assertEqual({r["v"] for r in n}, {x ^ 4 for x in original})

    def test_archive(self):
        data = projection.replay()
        self.assertEqual(data["totals"]["all"]["strict"], 1827176)
        self.assertEqual(data["totals"]["all"]["cofactor"], 2409514)
        self.assertEqual(
            data["replicas"]["2"]["strict"],
            [[1, 1, 0, 24576], [4, 4, 0, 32768], [6, 6, 0, 32768]],
        )

    def test_empty_gate(self):
        net.wire_map(" sg13cmos5l_fill_2 BLOCK ();")
        self.assertRaises(ValueError, net.wire_map, " sg13cmos5l_and2_1 g0 ();")


@unittest.skipUnless((CMOS / "lib").is_dir(), "requires the pinned IHP library")
class Actual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = json.loads(gzip.decompress(preflight.BUNDLE.read_bytes()))["mapped.v"]
        cls.design = integrated.Circuit(src)

    def test_prefix(self):
        for bit in (1, 4, 6):
            w = self.design.words[2]
            values = w.changes(bit)
            g = w.c.drivers[w.ends[bit]]
            self.assertEqual(w.c.pins[g][0], "sg13cmos5l_a21oi_1")
            v = {p: values[k] for p, k in w.c.ins[g].items()}
            self.assertEqual(v["A1"][0] ^ v["A1"][1], MASK)
            self.assertEqual(v["A2"], (0, 0, MASK))
            self.assertEqual(
                projection.influence(
                    projection.table("sg13cmos5l_a21oi_1", "Y", "B1"), v, MASK
                ),
                MASK,
            )
            self.assertEqual(chains.exact(w, values, bit, bit)[1], 0)
            self.assertEqual(
                chains.exact(
                    self.design.words[3], self.design.words[3].changes(bit), bit, bit
                )[1].bit_count(),
                24576 if bit == 1 else 32768,
            )

    def test_partition(self):
        w = self.design.words[0]
        data = w.changes(0)
        rows = chains.exact(w, data, 0, 0)[2]
        self.assertEqual(len(rows), 2)
        for path in rows:
            description = chains.describe_one(
                w, 0, 0, data, path, chains.pairs.first(path.mask)
            )
            result, stable = feasibility.solve(
                w, description, [w.fixed_mask(x) for x in range(2)], data
            )
            self.assertEqual(stable, path.mask)
            self.assertEqual(result["programmable_equal"]["count"], 2**28)
            self.assertEqual(result["single_equal"]["count"], 2**14)
            self.assertEqual(result["programmable_direction"]["count"], 2**29)
            bad = {**description, "bit": 1}
            self.assertRaises(ValueError, feasibility.solve, w, bad, [], data)
