"""Negative controls on isolated pieces of the move archive."""

import copy
import json
import unittest

from manufacturing.density import combine as C

from . import patches as P
from . import series as S


class Moves(unittest.TestCase):
    def setUp(self):
        # Two small rectangles merge into a better one. Keep a third
        # untouched island to test the surviving-neighbor check.
        self.before = [
            (420, 420, 1420, 1420),
            (1840, 420, 2840, 1420),
            (3400, 420, 4400, 1420),
        ]
        self.after = [(420, 420, 2840, 1420), self.before[-1]]
        stage = {
            "arguments_nm": [1225, 1125, 7, 0],
            "proposed": 2,
            "checked": 1,
            "moves": [[420000, self.before[:2], self.after[:1]]],
            "islands": 2,
            "fill_nm2": C.measure(self.after),
        }
        self.doc = S.parse(self.before, S.as_text([stage], self.after))

    def review(self, doc, wires=None):
        return P.proof(wires or [], self.before, doc, P.MENU[0])

    def test_surviving_geometry(self):
        self.assertEqual(self.review(self.doc), self.after)
        with self.assertRaises(ValueError):
            self.review(self.doc, [(1500, 1500, 1800, 1950)])

    def test_malformed(self):
        for what in [
            "gain",
            "counts",
            "repeated",
            "boundary",
            "grid",
            "stale",
            "final",
            "transcript",
            "neighbor",
        ]:
            d = copy.deepcopy(self.doc)
            phase = d["passes"][0]
            op = phase["moves"][0]
            if what == "gain":
                op[0] += 1
            elif what == "counts":
                phase["checked"] = 0
            elif what == "repeated":
                op[1][0] = op[1][1]
            elif what == "stale":
                d["initial"] = "0" * 64
            elif what == "final":
                d["final"] = "1" * 64
            elif what == "transcript":
                d["stdout"] = "0" * 64
            else:
                op[2][0] = {
                    "boundary": (415, 420, 2840, 1420),
                    "grid": (421, 420, 2840, 1420),
                    "neighbor": (420, 420, 3000, 1420),
                }[what]
                op[0] = C.measure(op[2]) - C.measure(op[1])
            with self.subTest(what=what), self.assertRaises(ValueError):
                self.review(d)

    def test_full_counts(self):
        doc = json.loads(P.RECORD.read_bytes())
        self.assertFalse(
            doc["approved"]
            or doc["physical"]
            or doc["integrated"]
            or doc["result"]["meets"]
        )
        self.assertEqual(doc["result"]["deficit_nm2"], 10284240)
        self.assertEqual(doc["menu"], P.MENU)
        self.assertEqual(len(doc["steps"]), len(P.MENU))
        self.assertEqual(
            [len(s["passes"][0]["moves"]) for s in doc["steps"]],
            [4, 4, 2, 1, 0, 0, 1, 0],
        )


if __name__ == "__main__":
    unittest.main()
