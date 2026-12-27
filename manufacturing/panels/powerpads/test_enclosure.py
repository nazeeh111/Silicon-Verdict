"""Corner checks, overlapping shapes, false passes and changes to the power grid."""

import json
import unittest
from copy import deepcopy
from itertools import product

from manufacturing.panels.full_setback import inputs
from manufacturing.records import digest, formatted

from . import arrays, grow, independent


class Enclosures(unittest.TestCase):
    def test_all_directions(self):
        pad = (5080, 5855, 6920, 6145)
        # Exercise a diagonal wire, opposing fill constraints and an existing
        # metal spacing that is less than the conservative extension rule.
        for obs in (
            [],
            [((7070, 6340, 7290, 7800), 240)],
            [((5020, 6590, 7640, 8020), 420), ((4720, 4300, 6910, 5395), 420)],
            [((7115, 5785, 7415, 6140), 240)],
        ):
            best = {c: (0, pad) for c in grow.LEVELS}
            for a, d in product(range(0, 46, 5), repeat=2):
                for b in range(0, 76, 5):
                    for t in range(0, min(75, 100 - b) + 1, 5):
                        k = max(a, b, d, t)
                        moved = (5080 - a, 5855 - b, 6920 + d, 6145 + t)
                        if all(
                            independent.spacing(moved, box, gap) for box, gap in obs
                        ):
                            value = (1840 + a + d) * (290 + b + t) - 1840 * 290
                            if value > best[k][0] or (
                                value == best[k][0] and moved < best[k][1]
                            ):
                                best[k] = value, moved
            current = (0, pad)
            got = grow.capacities(pad, obs)
            for c in grow.LEVELS:
                current = min((best[c], current), key=lambda u: (-u[0], u[1]))
                self.assertEqual(got[c], current)

    def test_equal_distance_and_near_miss(self):
        a = (0, 0, 200, 200)
        for b, ok in (
            ((344, 392, 650, 740), True),
            ((344, 391, 650, 740), False),
            ((620, 0, 800, 600), True),
            ((619, 0, 800, 600), False),
        ):
            d = 420 if b[0] > 600 else 240
            self.assertIs(independent.spacing(a, b, d), ok)
            self.assertEqual(grow.gap2(a, b) >= d * d, ok)

    def test_union(self):
        r = (0, 0, 1840, 290)
        self.assertEqual(independent.union([r, r]), 1840 * 290)
        self.assertEqual(independent.union([r, r, (-35, -35, 1875, 325)]), 1910 * 360)

    def test_grid(self):
        self.assertEqual(len(arrays.expect()), 160)
        self.assertEqual(list(arrays.expect().values()).count("VGND"), 80)
        with self.assertRaisesRegex(ValueError, "changed via cell"):
            arrays.verify_master({m: [] for m in arrays.MASTERS})
        with self.assertRaisesRegex(ValueError, "bound layout"):
            arrays.validate(b"bad", [], [])
        with self.assertRaisesRegex(ValueError, "multiplicity"):
            list(grow.local([], [], [(12880, 7560)]))

    def test_selection(self):
        data = json.loads((arrays.HERE / "selection.json").read_bytes())
        chosen = data["selection"]
        self.assertEqual(chosen["count"], 91)
        self.assertEqual(chosen["peak_nm"], 35)
        self.assertEqual(chosen["margin_nm2"], 1048660)
        self.assertEqual(sum(e["added_nm2"] for e in chosen["edits"]), 11332900)
        self.assertEqual(chosen["total_nm2"], inputs.TARGET + 1048660)
        self.assertEqual(
            data["checks"]["union_nm2"], [5212009100, 5223342000, 10962474100]
        )
        self.assertEqual(data["checks"]["count_minus_one_limit_nm2"], 11250625)
        self.assertEqual(data["geometry"]["power"]["length"], 64 * 91)
        self.assertEqual(digest((arrays.HERE / "plan.md").read_bytes()), arrays.PLAN)
        self.assertEqual(data["decision"], "HOLD")
        self.assertIs(data["approved"], False)
        self.assertEqual(formatted(data), (arrays.HERE / "selection.json").read_bytes())

    def test_invalid_change(self):
        valid = json.loads((arrays.HERE / "selection.json").read_bytes())["selection"]
        original = valid["edits"][0]
        old = arrays.shift(arrays.ORIGIN, *original["at"])
        bad = deepcopy(valid)
        bad["edits"][0]["new"][1] += 1
        with self.assertRaisesRegex(ValueError, "incorrect enlargement"):
            independent.geometry([old, old], [], bad)
        with self.assertRaisesRegex(ValueError, "wire spacing"):
            independent.geometry(
                [old, old, (old[2] + 240, old[1], old[2] + 440, old[3])], [], valid
            )
        with self.assertRaisesRegex(ValueError, "fill spacing"):
            independent.geometry(
                [old, old], [(old[2] + 420, old[1], old[2] + 1470, old[3])], valid
            )


if __name__ == "__main__":
    unittest.main()
