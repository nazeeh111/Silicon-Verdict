"""Regression and fault checks before tool measurements."""

import copy
import itertools
import unittest

import digits
import rewrite as r


class Coefficients(unittest.TestCase):
    def test_sign_protocol(self):
        mock = {"sample": ["k33x35"], "stress": ["k61x63"]}

        def always_nearest(i, batch):
            return dict.fromkeys(batch, "132 32 1 33 -2 34 3 35 4")

        result = digits.generate(mock, always_nearest)
        for k, steps in digits.verify(mock, result).items():
            x, y = r.FRAME[k]
            self.assertEqual((x, y), r.exact(digits.compile_steps(steps)))
            for j, c in enumerate((x, y)):
                self.assertEqual(
                    c, sum(row[j] << step for step, row in enumerate(steps))
                )
        with self.assertRaises(ValueError):
            altered = copy.deepcopy(result)
            altered["calls"][0]["trace"][0]["prompt"] += "!"
            digits.verify(mock, altered)
        with self.assertRaises(ValueError):
            digits.score("12 32 0 33 -1 34 nan 35 0")
        with self.assertRaises(ValueError):
            digits.score("120 32 0 33 1 35 1 34 3")

    def test_rotations(self):
        for pick in range(4):
            raw = []
            for rot in range(4):
                logits = [float(i == (pick - rot) % 4) for i in range(4)]
                raw.append(
                    "10" + "".join(f" {32 + i} {z}" for i, z in enumerate(logits))
                )
            self.assertEqual(digits.decode(raw), (pick, [pick] * 4))

    def test_generalization(self):
        for x, y in r.project.TASKS.values():
            for a in r.project.METHODS[:-1]:
                code = r.code(x, y, a)
                self.assertEqual(code, tuple(r.project.Graph(x, y, a).ops))
                self.assertEqual(r.exact(code), (x, y))
        self.assertEqual(len(set(r.order())), 120)
        self.assertEqual(
            set(r.FRAME.values()), set(itertools.combinations(range(33, 64, 2), 2))
        )

    def test_arithmetic(self):
        for x, y in ((3, 7), (19, 25), (3, 31)):
            for _, c, _ in r.menu(x, y):
                self.assertEqual(r.exact(c), (x, y))
        with self.assertRaisesRegex(ValueError, "wrong coefficient"):
            r.Program(3, 7, r.code(3, 5, "signed"))
        with self.assertRaises(ValueError):
            r.exact([("+", 0, 3)])
        with self.assertRaises(ValueError):
            r.exact([("<<", 0, 8)])
        with self.assertRaises(ValueError):
            r.exact([("+", 0, 1), ("+", 1, 0)])

    def test_fit(self):
        m = r.fit()
        self.assertEqual(m["rows"], 150)
        for x, y in r.project.TASKS.values():
            s = r.features(r.code(x, y, "signed"))
            self.assertEqual(r.forecast(s, s, m)[0], 0)


if __name__ == "__main__":
    unittest.main()
