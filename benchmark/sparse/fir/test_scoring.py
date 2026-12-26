"""Read exact contrasts from the preference table without consulting the scorer."""

import unittest

from ..accumulate import learn as L
from . import frame as F
from . import place
from . import score as S


def record(words):
    sides = {
        "left": {"views": {}, "def_sha256": "left"},
        "right": {"views": {}, "def_sha256": "right"},
    }
    for column, t in zip(L.COLUMNS, words, strict=True):
        c, s, _ = column.split("_")
        sides[s]["views"][c] = {"period_fs": t, "setup": [[20000000 - t, "X"]] * 10}
    return {"issues": [], "sides": sides}


class Stress(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = place.frozen()

    def test_exact_tie(self):
        data = {k: record([1200] * 6) for k in self.book["screen"]}
        rows, _, roots, stats = S.analyze(self.book, data)
        self.assertEqual(len(rows), 64)
        self.assertTrue(all(r["common_winner"] == 1 for r in rows))
        self.assertTrue(all(v["tie"]["radius_ps"] == "0" for v in roots.values()))
        self.assertEqual(stats["all"]["tie"], 2880)

    def test_hidden_failure(self):
        data = {
            k: record([1100 + index % 13] * 6)
            for index, k in enumerate(self.book["screen"])
        }
        case = self.book["tasks"]["f0v6"]
        j = next(
            k
            for k in case["jobs"]
            if all(r["chosen"] != k for r in case["votes"].values())
        )
        data[j] = {"issues": ["hypothetical antenna violation"]}
        rows, _, _, stats = S.analyze(self.book, data)
        self.assertNotIn("f0v6", {r["task"] for r in rows})
        self.assertEqual(len(rows), 63)
        self.assertEqual(stats["all"]["task_excluded"], 45)
        self.assertEqual(stats["reference"]["task_excluded"], 3)
        with self.assertRaises(ValueError):
            S.analyze(self.book, {k: v for k, v in data.items() if k != j})
        self.assertEqual(F.coefficients(0, 6), (1, -4, 4, -1))


if __name__ == "__main__":
    unittest.main()
