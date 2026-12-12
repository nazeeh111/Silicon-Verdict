"""Mutations target the audit, separate from the registered implementation."""
import copy
import unittest

from audit import DATA, HERE, SEEDS, assess_pair, group, read_json, rotations, rows


class AdversarialAudit(unittest.TestCase):
    def test_rotation(self):
        t = next(iter(read_json(HERE/"choices.json")["tasks"].values()))
        self.assertEqual(rotations(t)[0], "skew")
        for k, value in (("rotation",2),("pick","direct"),("top_letter","A"),
                         ("response",t["replies"][3]["response"])):
            bad = copy.deepcopy(t)
            bad["replies"][0][k] = value
            with self.assertRaises(ValueError):
                rotations(bad)
        t["scores"]["skew"] -= 1
        with self.assertRaisesRegex(ValueError, "logit sum"):
            rotations(t)

    def test_pair_evidence(self):
        g = group([DATA/"routes.csv"])
        plan = read_json(DATA/"lock.json")
        pairs = rows(DATA/"pairs.csv")
        for flag in ("same_cone", "opposite_seed_signs", "reference_draw"):
            row = next(r for r in pairs if r[flag] == "1")
            f = g[row["task"]]
            ref = plan["tasks"][row["task"]]["reference_alternative"]
            assess_pair(f, ref, row)
            for k in (flag, "delta_route_ps", "ticks_route", *("delta_"+s for s in SEEDS)):
                with self.assertRaises(ValueError):
                    assess_pair(f, ref, {**row, k:"0" if k == flag else "-999999"})


if __name__ == "__main__":
    unittest.main()
