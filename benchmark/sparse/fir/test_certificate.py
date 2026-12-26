"""Exercise the independent reader on archived and corrupted observations."""

import json
import unittest
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import product

from . import audit
from .certificate import Certificate, confirm_root, losses, width


class Algebra(unittest.TestCase):
    def test_cancellations(self):
        for u, v, x, y in product(range(4), repeat=4):
            a = Counter([u, v])
            a.subtract([x, y])
            self.assertEqual(width(u, v, x, y), sum(map(abs, a.values())))

    def test_fraction_against_every_vertex(self):
        data = {"a": [91, 93], "b": [90, 96], "c": [96, 91]}
        for second in (0, 1):
            part = (0, second)
            for labels in ("abc", "aac", "abb", "aaa"):
                ids = dict(zip(data, labels, strict=True))
                keys = list(product(sorted(set(ids.values())), range(second + 1)))
                profile = Certificate(data, "a", "b", ids, part)
                values = []
                for point in product((-7, 7), repeat=len(keys)):
                    delta = dict(zip(keys, point, strict=True))
                    shifted = {
                        j: [
                            12 * t + delta[ids[j], c]
                            for t, c in zip(row, part, strict=True)
                        ]
                        for j, row in data.items()
                    }
                    loss = losses(shifted)
                    values.append(loss["a"] - loss["b"])
                self.assertEqual(
                    profile.upper(Fraction(7, 3)), Fraction(max(values), 3)
                )

    def test_crossed_sharing_is_outside_the_hypothesis(self):
        # Counterexample in the paper. Equal shifts in both columns give
        # the true maximum. Independent termwise maxima cannot coexist.
        grid = [Fraction(i, 16) for i in range(-4, 5)]
        realized = []
        for x, y in product(grid, repeat=2):
            d = losses(
                {"a": [12 + x, 12 + y], "b": [3 + y, 3 + x], "k": [2 + x, 2 + y]}
            )
            self.assertEqual(d["a"], 10)
            self.assertEqual(d["b"], 1 + abs(x - y))
            realized.append(d["a"] - d["b"])
        self.assertEqual(max(realized), 9)
        rhs = max(
            min(
                (ta - tk) - (tb - tj) + Fraction(1, 4) * width(a, j, k, b)
                for tb, b in [(3, 1), (3, 0)]
                for tj, j in [(12, 1 - b), (3, b), (2, 1 - b)]
            )
            for ta, a in [(12, 0), (12, 1)]
            for tk, k in [(12, a), (3, 1 - a), (2, a)]
        )
        self.assertEqual(rhs, Fraction(19, 2))

    def test_first_zero(self):
        data = {"a": [2], "b": [3]}
        ids = {"a": 0, "b": 1}
        lo = Certificate(data, "b", "a", ids, [0])
        hi = Certificate(data, "a", "b", ids, [0])
        ans = {
            "sum_fs": -1,
            "tie": {
                "radius_ps": "1/2000",
                "quarter_fs": "2",
                "bracket": [1, 2],
                "values": [-2, 0],
            },
        }
        self.assertEqual(confirm_root([(lo, hi)], -1, ans), Fraction(1, 2000))
        for key, v in [
            ("radius_ps", "1/2500"),
            ("quarter_fs", "0"),
            ("bracket", [0, 2]),
            ("values", [-3, 0]),
        ]:
            variant = deepcopy(ans)
            variant["tie"][key] = v
            with self.assertRaises(ValueError):
                confirm_root([(lo, hi)], -1, variant)


class Changed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = audit.HERE / "records"
        cls.maps = audit.reports(cls.p, ["map-a"])
        cls.data = audit.reports(cls.p, "a")
        cls.rows = audit.table(cls.p / "timing.csv", "job")
        cls.choices = json.loads((audit.HERE / "predictions.json").read_bytes())[
            "tasks"
        ]["f0v6"]

    def test_held_out(self):
        key = "f0v6-folded"
        data = self.data[key]
        first = self.maps[key]
        row = self.rows[key,]
        audit.timing(data, first, row, 34)
        for field in (
            "hold",
            "setup",
            "annotation",
            "warning",
            "clock",
            "word",
            "issue",
        ):
            x = deepcopy(data)
            block = x["sides"]["left"]
            view = block["views"]["ff"]
            if field in ("hold", "setup"):
                view[field].pop()
            elif field == "annotation":
                view["signal_annotation"] = False
            elif field == "warning":
                view["limit_violations"] = 1
            elif field == "word":
                block["domain"]["words"] -= 1
            elif field == "clock":
                block["clock"]["sinks"] -= 1
            else:
                x["issues"].append("exclusion")
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit.timing(x, first, row, 34)
        modified = dict(row)
        modified["ss_right_fs"] = str(int(row["ss_right_fs"]) + 1)
        with self.assertRaisesRegex(ValueError, "differs from slack"):
            audit.timing(data, first, modified, 34)

    def test_wrong_assignment(self):
        t = {
            j: [int(self.rows[j,][col]) for col in audit.COLUMNS]
            for j in self.choices["jobs"]
        }
        cert = Certificate(
            t, "f0v6-csa", "f0v6-folded", {j: j for j in t}, tuple(range(6))
        )
        saved = json.loads(audit.read(self.p / "offsets.json.z"))["f0v6"][
            "source-free"
        ]["radii"]["10"]["high"]
        cert.upper(40000, saved)
        for k, v in [
            ("value_quarter_fs", 0),
            ("signs", [0] * 60),
            ("competitor", "unsupported"),
            ("setting", -1),
        ]:
            with self.subTest(key=k), self.assertRaises(ValueError):
                cert.upper(40000, {**saved, k: v})

    def test_switch(self):
        t = self.choices
        ids = {j: self.maps[j]["map"] for j in t["jobs"]}
        costs = {j: int(self.rows[j,]["loss_fs"]) for j in ids}
        row = audit.table(self.p / "tasks.csv", "task")["f0v6",]
        audit.decisions(row, t, costs, ids)
        for k, v in [
            ("fitted", row["mapped"]),
            ("status", "excluded"),
            ("changed", "0"),
            ("oracle_fs", "1"),
        ]:
            with self.assertRaises(ValueError):
                audit.decisions({**row, k: v}, t, costs, ids)


if __name__ == "__main__":
    unittest.main()
