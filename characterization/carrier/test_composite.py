"""Use a recovered trial and isolated synthetic faults, never simulated measurements as die data."""

import copy
import unittest

from . import composite, joint, replay


class Rejection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = composite.layout("tt", "slice", "probe")

    def fixtures(self):
        # These stand-ins exercise aggregation only. They have no job identity.
        group = {k: copy.deepcopy(self.raw) for k in composite.MODES}
        for e in group.values():
            del e["run"]
        guard = group["guard"]["score"]
        guard.update(all_bits=True, wrong=[], classification="both")
        for obs in guard["observed"].values():
            obs.update(target="good", both=True)
        return group

    def test_missing(self):
        out = composite.contrast({"probe": self.raw})
        self.assertEqual(out["missing"], ["guard", "refined"])
        self.assertEqual(out["decision"], "withheld")
        self.assertEqual(self.raw["score"]["wrong"], [81, 105])
        self.assertTrue(self.raw["report"]["sensitivity"]["stable"])

    def test_neighbor_guard(self):
        group = self.fixtures()
        self.assertEqual(composite.contrast(group)["decision"], "skew")
        guard = group["guard"]["score"]
        guard.update(wrong=[16], all_bits=False)
        self.assertTrue(guard["qualified"])
        self.assertEqual(composite.contrast(group)["flags"], ["guard_incorrect"])
        self.assertEqual(composite.contrast(group)["decision"], "withheld")

    def test_interval_rule(self):
        group = self.fixtures()
        t = group["refined"]["terminal"]
        t["highs_fs"][1] += 10000
        self.assertEqual(composite.contrast(group)["decision"], "skew")
        t["highs_fs"][1] += 1
        changed = composite.contrast(group)
        self.assertEqual(changed["decision"], "withheld")
        self.assertEqual(changed["flags"], ["clock_shift"])
        self.assertEqual(changed["max_change_fs"], 10001)

    def test_changed_label_and_sample(self):
        group = self.fixtures()
        alt = group["refined"]
        alt["score"]["observed"]["12"]["low"] = "wrong"
        self.assertIn("changed_classification", composite.contrast(group)["flags"])
        alt["states"]["96"][-1] = None
        self.assertIn("changed_primary_state", composite.contrast(group)["flags"])
        alt["report"]["sensitivity"]["stable"] = False
        self.assertIn("refined_grid", composite.contrast(group)["flags"])
        self.assertEqual(composite.contrast(group)["decision"], "withheld")

    def test_paired_outcomes(self):
        group = self.fixtures()
        models = {"supported": {"direct-tt": "both", "high-current-tt": "skew"}}
        out = composite.compare("tt", models, {"slice": group})
        self.assertEqual(out["closure"], "withheld")
        self.assertEqual(out["direct_vs_replay"], "different")
        self.assertEqual(out["vs_replay"], {"slice": "same", "bank": "withheld"})
        with self.assertRaises(ValueError):
            composite.compare("ff", models, {"slice": group})

    def test_classifications(self):
        row = self.raw["score"]
        self.assertEqual(replay.agreement(row, row), "skew")
        for bit in range(124):
            for count in range(4):
                self.assertIn(joint.oracle(bit, count), (0, 1))


class Recording(unittest.TestCase):
    def test_save_only(self):
        cols = ["pin", "supply"]
        meta = {"observables": {"supply": "i(Vdd)", "pin": "v(n1)"}}
        deck = ".control\nset numdgt=10\ntran 3p 51000p 0 3p\nwrdata raw.dat v(n1) i(Vdd)\n.endc\n.end\n"
        after = joint.restrict_recording(deck, cols, meta)
        self.assertEqual(after, deck.replace("tran 3p", "save v(n1) i(Vdd)\ntran 3p"))
        for bad, names in [
            (deck, cols[:1]),
            (deck, cols[::-1]),
            (after, cols),
            (deck.replace("i(Vdd)", "i(Vio)"), cols),
        ]:
            with self.assertRaises(ValueError):
                joint.restrict_recording(bad, names, meta)
