"""Controls independent of trained parameters, plus corruption tests on the ledger."""

import copy
import unittest

from .program import (
    LOCK,
    MODES,
    RELEASE,
    SETTINGS,
    SIZES,
    audit,
    bits,
    check_program,
    evaluate,
    sha,
)

# a XOR b, ab, c(a XOR b), a XOR b XOR c, ~(ab) AND ~(c(a XOR b))
EXAMPLE = {
    "gates": [[0, 1, 4], [0, 1, 0], [2, 3, 0], [2, 3, 4], [4, 5, 3]],
    "roots": [12, 15],
    "charge": 64,
}


def empty():
    return {
        "schema": "sv-sparse-1",
        "pinned": sha(LOCK),
        "sizes": SIZES,
        "search": SETTINGS,
        "groups": [
            {
                "p": p,
                "method": name,
                "visits": {"2": 8} if name in ("sparse", "shift") else {},
                "cases": [
                    {"mask": mask, "calls": 1, "programs": []} for mask in range(8)
                ],
            }
            for p in range(4)
            for name in MODES
        ],
    }


class Compressor(unittest.TestCase):
    def test_shards(self):
        self.assertEqual(
            [x["name"] for x in RELEASE["shards"]],
            [f"experts-{i:04d}.safetensors" for i in range(38)],
        )
        self.assertEqual(sum(x["bytes"] for x in RELEASE["shards"]), 1027378688)
        self.assertEqual(len({x["sha256"] for x in RELEASE["shards"]}), 38)
        self.assertEqual(SIZES["active"], SIZES["shared"] + SIZES["per_expert"])
        self.assertEqual(
            SIZES["total"], SIZES["shared"] + SIZES["experts"] * SIZES["per_expert"]
        )

    def test_independent_arithmetic(self):
        seen = set()
        for p in range(4):
            for m in range(8):
                outputs = []
                for row in range(8 << p):
                    x = [(row >> j) & 1 for j in range(3 + p)]
                    terms = [x[2 * j] * x[2 * j + 1] for j in range(p)] + x[2 * p :]
                    outputs.append(
                        sum(1 - t if m & (1 << i) else t for i, t in enumerate(terms))
                    )
                    self.assertEqual(outputs[-1], bits(p, m, row))
                seen.add(tuple(outputs))
        self.assertEqual(len(seen), 32)

    def test_polarity(self):
        for k in range(5):
            for row in range(4):
                a, b = row & 1, row >> 1
                self.assertEqual(
                    evaluate([[0, 1, k]], [4, -2], 2, row),
                    [a * b, (1 - a) * b, a * (1 - b), (1 - a) * (1 - b), a ^ b][k],
                )
                self.assertEqual(evaluate([], [-1, -2], 2, row), 1)
        self.assertEqual(check_program(0, 0, EXAMPLE), 64)

    def test_wrong_answer(self):
        for key, bad in (
            ("roots", [13, 15]),
            ("roots", [12, 16]),
            ("charge", 63),
            ("gates", [[0, 0, 4]]),
            ("gates", [[0, 3, 0]]),
            ("gates", [[True, 2, 1]]),
        ):
            with self.assertRaises(ValueError):
                check_program(0, 0, {**EXAMPLE, key: bad})

    def test_fixed_population(self):
        study = empty()
        self.assertEqual(list(audit(study).values()), [None] * 128)
        study["groups"][0]["cases"][0]["programs"] = [EXAMPLE]
        self.assertEqual(audit(study)[0, 0, "sparse"], EXAMPLE)
        for change in (
            lambda g: g.pop(),
            lambda g: g[0]["cases"].reverse(),
            lambda g: g[0]["cases"][0]["programs"].append(EXAMPLE),
            lambda g: g[0]["visits"].clear(),
            lambda g: g[0]["visits"].update({"1216": 8}),
            lambda g: g[1]["visits"].update({"2": 8}),
        ):
            corrupted = copy.deepcopy(study)
            change(corrupted["groups"])
            with self.assertRaises(ValueError):
                audit(corrupted)
