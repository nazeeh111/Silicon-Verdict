"""Adversarial examples for the fixed rule, plus real earlier state records."""

import unittest
from copy import deepcopy

from characterization.words import evaluate

from . import decision, inputs, reference


def sample(values):
    v = {str(k): [x, x] for k, x in enumerate(values, 10)}
    good = None not in values
    return {
        "measurements": {
            name: {"reads": deepcopy(v), "pin": {"period_fs": 1300000}}
            for name in inputs.MODES
        },
        "flags": [] if good else ["probe_indeterminate", "refined_indeterminate"],
        "score": evaluate.observation(v) if good else None,
    }


def grid():
    return {
        w: {
            p: sample(
                [12, 12, 12, 12]
                if p < 1670
                else [28, 12, 12, 28]
                if p <= 1730
                else [28, 28, 28, 28]
            )
            for p in inputs.TIMES
        }
        for w in ("fixed", "half")
    }


class Trials(unittest.TestCase):
    def setUp(self):
        self.data = grid()
        self.guards = {"fixed": True, "half": True}

    def report(self):
        return decision.assess(self.data, self.guards, True)

    def test_narrowest_pass(self):
        r = self.report()
        self.assertEqual(r["primary"], "supported")
        self.assertEqual(r["word_only_open_ps"], [1695, 1705])
        self.assertEqual(r["residual_ps"], 10)
        self.assertEqual(r["pair_intervals_ps"]["half"], [[60, 120], [60, 120]])
        self.assertEqual(r["max_abs_pin_change_fs"], 0)

    def test_aggregate_hides_a_copy(self):
        self.data["fixed"][1670] = sample([28, 28, 12, 28])
        self.assertEqual(self.data["fixed"][1670]["score"]["witness"], "binary")
        r = self.report()
        self.assertEqual(r["sampled"], "contradicted")
        self.assertEqual(r["primary"], "not_supported")
        self.assertEqual(r["word_counterexamples"], [["fixed", 1670, "11", 28]])
        self.assertEqual(r["lane_reversals"], [["fixed", "11", [[1670, 1700]]]])
        self.assertIsNone(r["word_only_open_ps"])

    def test_ambiguous_neighbor(self):
        self.data["half"][1670] = sample([28, 28, None, 28])
        r = self.report()
        self.assertEqual(r["word_counterexamples"], [["half", 1670, "11", 28]])
        self.assertEqual(r["sampled"], "contradicted")
        self.assertEqual(r["primary"], "withheld")
        self.assertIsNone(r["residual_ps"])
        self.data["half"][1670]["flags"].append("refined_control")
        self.assertEqual(self.report()["word_counterexamples"], [])

    def test_censoring(self):
        for p in (1760, 1825):
            self.data["fixed"][p] = sample([28, 12, 28, 28])
        r = self.report()
        self.assertEqual(r["unbracketed"], [["fixed", "11", "all_fail"]])
        self.assertEqual(r["sampled"], "matched")
        self.assertEqual(r["primary"], "not_supported")
        self.assertIsNone(r["word_only_open_ps"])

    def test_distinct_low_bits(self):
        self.data["half"][1730] = sample([28, 13, 12, 28])
        r = self.report()
        self.assertEqual(r["word_only_open_ps"], [1695, 1705])
        self.assertEqual(r["primary"], "not_supported")
        self.assertEqual(r["low_bit_counterexamples"], [["half", 1730, "11", 13]])

    def test_control_veto(self):
        self.guards["fixed"] = False
        r = self.report()
        self.assertEqual(r["primary"], "withheld")
        self.assertIsNone(r["residual_ps"])
        self.guards["fixed"] = True
        self.data["half"][1575] = None
        self.assertEqual(self.report()["primary"], "withheld")
        self.data["half"][1700] = sample([28, 12, 13, 28])
        with self.assertRaisesRegex(ValueError, "common stimulus"):
            self.report()

    def test_shared_timing(self):
        self.assertEqual(inputs.wave("half", 1700), inputs.wave("fixed", 1700))
        self.assertEqual(len(inputs.locked()), 22)
        for p in inputs.TIMES:
            self.assertEqual(inputs.wave("half", p), inputs.joint.source(p))
        for which, key in (("fixed", "z"), ("half", "f"), ("half", "g")):
            with self.assertRaises(ValueError):
                inputs.name(which, key, "probe")
        t = inputs.locked()
        rows = list(t.values())
        rows[0]["high_fs"] += 100
        with self.assertRaises(ValueError):
            inputs.validate(rows)

    def test_bridge(self):
        reference.check()


if __name__ == "__main__":
    unittest.main()
