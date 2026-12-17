"""Compare the continuous frontier with nearby exact actions and reject damaged proofs."""

import json
import unittest
from copy import deepcopy
from fractions import Fraction as Q

from . import frontier, gain
from . import verify_frontier as reader


class Frontier(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prepared = reader.prepare()
        cls.manifest = json.loads(frontier.PATH.read_bytes())

    def test_replay(self):
        self.assertEqual(frontier.certificate(), self.manifest)
        self.assertEqual(
            reader.check(self.manifest, self.prepared)["score_threshold"],
            [665620997, 665620998],
        )

    def test_combinations(self):
        value = frontier.score_factor
        lo, hi = self.manifest["decision_strictly_better_in_box"]["score_threshold"]
        bound = Q(self.prepared[1][-1]["factor"])
        for u in [
            value(0),
            bound,
            bound + Q(1, 10**32),
            value(10**9),
            value(2 * 10**9),
        ]:
            a = gain.terms(u)[0]
            for step in [-2 * 10**9, 0, lo, hi, 10**9, 2 * 10**9]:
                contrast = gain.contrast(a, value(step))
                self.assertNotEqual(contrast, 0)
                self.assertEqual(contrast < 0, u > bound and step >= hi)
        for k in [-2 * 10**9, -17 * 10**8]:
            self.assertEqual(gain.terms(value(k))[0], {})

    def test_bad_records(self):
        for path, malformed in [
            (("fabrication_approval",), True),
            (("project_measurements",), 1),
            (("cells", 0, "scores", 0), [0, 1]),
            (("cells", 1, "through_tie"), 22),
            (("cells", 3, "sign"), 1),
            (("cells", 3, "root", "above_below"), [19, 16]),
            (("cells", 3, "root", "signed_score_gain"), [665620998, 665620999]),
            (("cells", 1, "root", "A_B_C", 0), "1"),
            (("cells", 2, "root", "score_factor_cell", 0), "0"),
            (("decision_strictly_better_in_box", "condition"), "one sufficient"),
            (("decision_strictly_better_in_box", "score_threshold"), [0, 1]),
        ]:
            with self.subTest(field=path), self.assertRaises(ValueError):
                forged = deepcopy(self.manifest)
                item = forged
                for key in path[:-1]:
                    item = item[key]
                item[path[-1]] = malformed
                reader.check(forged, self.prepared)


if __name__ == "__main__":
    unittest.main()
