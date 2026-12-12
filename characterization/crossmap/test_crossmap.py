"""Small, adversarial tests for the common-choice study. No EDA install required."""

import json
import unittest

from .audit import HERE, best, check_scores, parse, pin_lead, reduce_terms, tradeoff
from .census import refine
from .independent import FULL, State
from .search import select


def example(pair=50_001, control=50_001, word=0, bit=1, words=5):
    row = {"exact": True, "bit": bit, "word": word, "words": words, "sha256": "0" * 64}
    for layout in ("area", "delay"):
        row[layout + "_direct"] = pair
        row[layout + "_challenger"] = -pair
        row[layout + "_control"] = control
    return row


class Boundaries(unittest.TestCase):
    def both(self, rows):
        a = select(rows)
        self.assertEqual(a, best(rows, "joint_score"))
        return a

    def test_strict_and_weighted(self):
        for margin in (49_999, 50_000, 50_001):
            with self.subTest(margin=margin):
                row = example(control=margin, words=31)
                selection = self.both([row])
                self.assertEqual(selection["clears_words"], 31 * (margin > 50_000))
                self.assertEqual(selection["positive_words"], 31)
        result = self.both([example(control=0)])
        self.assertEqual(result["positive_words"], 0)
        self.assertEqual(result["best"]["limiting"], ["area_control", "delay_control"])

    def test_do_not_choose_different_winners(self):
        row = example()
        row.update(delay_direct=-75_000, delay_challenger=75_000)
        result = self.both([row])
        self.assertEqual(result["positive_words"], 0)
        self.assertEqual(result["best"]["margin_fs"], -50_001)
        self.assertEqual(result["best"]["direction"], "challenger")

    def test_frontier_includes_strict_endpoint(self):
        rows = [example(pair=50_000), example(control=50_000, word=20)]
        self.assertEqual(tradeoff(rows)["first_uniform_reduction_fs"], 1)
        self.assertEqual(tradeoff(rows)["pair_tuples"], 5)
        self.assertIsNone(tradeoff(rows[:1])["first_uniform_reduction_fs"])
        rows[-1]["exact"] = False
        with self.assertRaisesRegex(ValueError, "uncertain"):
            tradeoff(rows)

    def test_tie_order_and_no_witness(self):
        missing = example(pair=5_000_000, control=9_000_000)
        missing["exact"] = False
        self.assertIsNone(self.both([missing])["best"])
        rows = [
            missing,
            example(-50_001, bit=0),
            example(bit=4),
            example(word=1023),
            example(word=9),
        ]
        opt = self.both(rows)
        self.assertEqual(opt, self.both(list(reversed(rows))))
        self.assertEqual(opt["exact_words"], 20)
        self.assertEqual(opt["best"]["word"], 9)
        self.assertEqual(opt["best"]["target"], 1)
        self.assertEqual(opt["best"]["direction"], "direct")

    def test_reconvergence_and_controlling_input(self):
        s = State(0, FULL)
        t = s & ~s
        self.assertEqual((t.before, t.after), (0, 0))
        self.assertNotEqual(t.hi, t.lo)
        forced = t & State(0)
        self.assertEqual((forced.hi, forced.lo), (0, 0))
        self.assertEqual(
            refine(255, [0b10101010, 0b11001100, 255, 0b11001100]), [17, 34, 68, 136]
        )

    def test_signed_sdf_and_minimum_control(self):
        views = ["ff", "tt", "ss"]
        times = {
            k: dict.fromkeys(views, value) for k, value in enumerate([60, 65, 70, 88])
        }
        times[3]["ss"] = 55
        pins = {
            k: {"timing": {key: {"lead_ps": [k, k + 1]} for key in views}}
            for k in times
        }
        terms = reduce_terms("area", range(4), pins, times, dict.fromkeys(views, 50))
        self.assertEqual(
            terms,
            {
                "area_direct": -10,
                "area_challenger": -23,
                "area_control": 5,
                "area_sdf_direct": 1000,
                "area_sdf_challenger": -3000,
                "area_sdf_control": -50,
            },
        )

    def test_wrong_pin_wrong_polarity(self):
        desc = {"path": [["ui_in[0]", 0, "ui_in[0]", "a/D"]], "capture_d": "a/D"}
        check = {
            "type": "check",
            "path_type": "max",
            "startpoint": "ui_in[0]",
            "endpoint": "a/D",
            "source_path": [
                {"pin": "ui_in[0]", "sv_transition": "^"},
                {"pin": "a/D", "sv_transition": "^"},
            ],
            "slack": 15e-9,
        }

        def value():
            return pin_lead(json.dumps({"checks": [check]}), desc)

        self.assertEqual(value(), 1_000_000)
        for pin, edge in (("b/D", "^"), ("a/D", "v")):
            check["source_path"][1].update(pin=pin, sv_transition=edge)
            with self.assertRaisesRegex(ValueError, "directed"):
                value()


class Record(unittest.TestCase):
    def setUp(self):
        self.summary = json.loads((HERE / "summary.json").read_bytes())
        self.table = (HERE / "scores.csv").read_bytes()
        self.rows = parse(self.table)

    def test_original_and_corrupt_domain(self):
        check_scores(self.summary, self.rows)
        for key in ("physical", "authorization", "prospective"):
            with self.assertRaisesRegex(ValueError, "scope"):
                check_scores(dict(self.summary, **{key: True}), self.rows)

    def test_dropped_weight_and_duplicate(self):
        with self.assertRaisesRegex(ValueError, "population"):
            check_scores(self.summary, self.rows[:-1])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            parse(self.table + self.table.splitlines(keepends=True)[-1])

    def test_bad_score(self):
        self.summary["results"]["add_draw"]["joint_score"]["best"]["margin_fs"] += 1
        with self.assertRaisesRegex(ValueError, "choice"):
            check_scores(self.summary, self.rows)

    def test_missing_negative_replay(self):
        self.summary["gates"]["area"]["false_pin_rejected"] = False
        with self.assertRaisesRegex(ValueError, "negative"):
            check_scores(self.summary, self.rows)


if __name__ == "__main__":
    unittest.main()
