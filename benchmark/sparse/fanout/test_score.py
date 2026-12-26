"""Adversarial controls for qualification and the paired order comparison."""

import unittest
from copy import deepcopy

from .. import measure as m
from . import audit, score


class ClockTests(unittest.TestCase):
    def test_clock(self):
        circuit = "sg13cmos5l_buf_4 clkbuf_0_clk (.A(clk), .X(mid));\nsg13cmos5l_buf_1 clkbuf_1_clk (.X(branch), .A(mid));"
        _, parents = audit.clock_map(circuit)
        self.assertEqual(parents, {"mid": "clk", "branch": "mid"})
        for old, new in [
            ("X(branch)", "X(mid)"),
            ("A(clk)", "A(clk), .A(clk)"),
            (".X(mid)", ".Q(mid)"),
            ("mid));", "mid), .B(mid));"),
        ]:
            with self.assertRaises(ValueError):
                audit.clock_map(circuit.replace(old, new))

    def test_pairs(self):
        a = {
            k: k
            for k in ("task", "a", "b", "a_job", "b_job", "ticks_gap", "ideal_gap_fs")
        }
        a.update(same_source=0, same_map=0, sample="reference")

        def one(x, y):
            return next(
                score.align_pairs(
                    [{**a, "routed_gap_fs": x}], [{**a, "routed_gap_fs": y}]
                )
            )

        witness = one(50001, -50001)
        self.assertEqual(witness["order_50ps"], "reversed")
        self.assertEqual(witness["gap_shift_fs"], -100002)
        self.assertEqual(one(-50000, 77001)["order_50ps"], "predictor_tie")
        self.assertEqual(one(-2, 0)["order"], "outcome_tie")
        self.assertEqual(one(None, 321)["order_50ps"], "unresolved")
        self.assertEqual(one(2, 0)["order_50ps"], "both_tie")
        change = dict(
            witness, b="different", a_job=witness["b_job"], b_job=witness["a_job"]
        )
        self.assertEqual(
            score.summarize_pairs([witness, change])["unique_sources"]["pairs"], 1
        )
        with self.assertRaisesRegex(ValueError, "duplicate conflict"):
            score.summarize_pairs([witness, dict(change, order="preserved")])
        with self.assertRaisesRegex(ValueError, "pair changed"):
            list(score.align_pairs([witness], [change]))

    def test_same_clock_control(self):
        forecast, raw = m.acquire()
        p = {key: m.views(row, "connected") for key, row in raw.items()}
        for role in m.ROLES:
            votes, pairs = m.comparisons(forecast, role, p, m.PRIMARY)
            rows = list(score.align_pairs(pairs, pairs))
            self.assertEqual(len(rows), 752)
            self.assertEqual(sum(x["order"] == "unresolved" for x in rows), 224)
            self.assertFalse(any(x["order"] == "reversed" for x in rows))
            self.assertEqual(len(list(score.compare_choices(votes, votes))), 224)
            report = list(score.by_group(forecast, role, p, votes))
            self.assertEqual(len(report), 35)
            r = next(x for x in report if x["policy"] == "sparse" and x["p"] == "all")
            self.assertEqual((r["regret_exact"], r["regret_unknown"]), (24, 8))
            self.assertEqual(
                (r["gain"], r["loss"], r["tie"], r["unresolved"]), (1, 1, 22, 8)
            )
            self.assertEqual((r["gain_50ps"], r["loss_50ps"]), (0, 0))
            alt = deepcopy(votes)
            alt[1]["chosen"] = "different"
            with self.assertRaisesRegex(ValueError, "reselected"):
                list(score.compare_choices(votes, alt))
            # Exclude a competitor independently of both selected layouts.
            subset = deepcopy(p)
            subset["p1m2-contract"][m.PRIMARY] = None
            v, _ = m.comparisons(forecast, role, subset, m.PRIMARY)
            row = next(
                t
                for t in score.by_group(forecast, role, subset, v)
                if t["policy"] == "sparse" and t["p"] == "all"
            )
            self.assertEqual(row["regret_bounded"], 1)
            self.assertEqual(row["regret_exact"], 23)


if __name__ == "__main__":
    unittest.main()
