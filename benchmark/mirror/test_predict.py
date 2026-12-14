"""Cheap controls, including a distinct floating-point fit to the 96 public examples."""

import csv
import json
import math
import unittest
from decimal import localcontext

import binding
import predict as v
import programs as p


def independent():
    with p.TRAINING.open() as f:
        data = list(csv.DictReader(f))
    x = [
        [
            math.log(int(r["ideal"]) / int(r["left_tt"])),
            *(
                math.log(int(r[k]))
                for k in ("left_tt", "fpga", "ticks", "depth", "gates", "lut", "adders")
            ),
        ]
        for r in data
    ]
    y = [math.log(int(r["right_tt"]) / int(r["left_tt"])) for r in data]
    n = len(data)
    xm = [math.fsum(c) / n for c in zip(*x, strict=True)]
    xs = [
        math.sqrt(math.fsum((t - m) ** 2 for t in c) / n)
        for c, m in zip(zip(*x, strict=True), xm, strict=True)
    ]

    def standardized(r):
        return [(t - m) / s for m, s, t in zip(xm, xs, r, strict=True)]

    x = list(map(standardized, x))
    bias = math.fsum(y) / n
    beta = [0.0] * 8
    prediction = [bias] * n
    # Cyclic coordinate descent on centered columns with diagonal n+4.
    for _ in range(3000):
        largest = 0.0
        for j, col in enumerate(zip(*x, strict=True)):
            change = (
                math.fsum(
                    (a - b) * c for a, b, c in zip(y, prediction, col, strict=True)
                )
                - 4 * beta[j]
            ) / (n + 4)
            beta[j] += change
            largest = max(largest, abs(change))
            for i, c in enumerate(col):
                prediction[i] += change * c
        if largest < 2e-16:
            break
    return [bias, *beta], xm, xs


class Locked(unittest.TestCase):
    def test_ridge(self):
        with localcontext() as ctx:
            ctx.prec = 50
            model = v.fit()
            self.assertEqual((model["n"], model["penalty"]), (96, 4))
            for k, vector in zip(("beta", "mean", "scale"), independent(), strict=True):
                for a, b in zip(vector, model[k], strict=True):
                    self.assertLess(abs(a - float(b)), 1e-12)
            row = dict.fromkeys(["ideal", *v.LABELS[1:]], 70000)
            model["beta"] = ["-1"] + ["0"] * 8
            self.assertEqual(v.adjust(model, row), 70000)

    def test_draw(self):
        group = {m: dict.fromkeys(v.FIRST, 4) for m in p.METHODS}
        task = next(iter(p.TASKS))
        first = v.select(group, task)
        self.assertNotEqual(first["reference"], "signed")
        self.assertEqual(first["challenge"], "direct")
        group["joint"].update(ticks=3, ideal=3, depth=5, fpga=5)
        self.assertEqual(v.select(group, task), {**first, "challenge": "joint"})
        group["binary"].update(ticks=3, ideal=1, depth=8, fpga=9)
        self.assertEqual(v.select(group, task)["challenge"], "binary")

    def test_scope(self):
        side = json.loads((p.SV4 / "records/physical.json").read_bytes())["panel"][0][
            "routes"
        ]["left"]
        self.assertTrue(v.qualifying(side))
        side["views"]["ff"]["limit_violations"] += 1
        self.assertFalse(v.qualifying(side))
        side["views"]["tt"]["setup_slack_fs"].pop()
        with self.assertRaises(ValueError):
            v.qualifying(side)
        with self.assertRaises(ValueError):
            v.verify_before("prepare")
        with self.assertRaises(ValueError):
            v.seal("evaluate")
        with self.assertRaises(ValueError):
            binding.tables("other")
        with self.assertRaises(ValueError):
            binding.fpga(b"[]", b"a,b")
        self.assertEqual(
            [len(binding.products(k)) for k in binding.STAGES], [309, 307, 307]
        )

    def test_matrix(self):
        self.assertEqual(
            v.solve([[v.D(3), v.D(2)], [v.D(2), v.D(5)]], [v.D(3), v.D(2)]), [1, 0]
        )
        with self.assertRaises(ValueError):
            v.solve([[0]], [0])


if __name__ == "__main__":
    unittest.main()
