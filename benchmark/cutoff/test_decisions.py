"""Negative and exact tests. These checks never read the new placement table."""

import copy
import itertools
import json
import random
import unittest
from fractions import Fraction as Q

import cohort as c
import decision_score as ds
import policy as p


def source_dependencies():
    data = json.loads(c.FIT.read_bytes())
    prior = ds.from_profiles(data)
    return data, prior


def mock_census():
    cfg, _ = source_dependencies()
    # Synthetic test only. Duplicate one known, eligible historical sample.
    rec = json.loads(c.previous.paths("base-right")[1].read_bytes())["observations"]
    exemplar = next(item for item in rec.values() if not item["issues"])
    tasks = [f"mock-{j}" for j in range(88)]
    raw = {
        k: {t + "_" + m: exemplar for t in tasks for m in p.METHODS} for k in p.CONTEXTS
    }
    desc = {m: {"ideal": 1500000, "spread": [0] * 8, "limits": 0} for m in p.METHODS}
    prior = {
        "visit": list(p.METHODS),
        "pick": {
            k: p.METHODS[0] for k in ("ideal", "calibrated", "ticks", "depth", "fpga")
        },
        "pairs": {a + "+" + b: a for a, b in itertools.combinations(p.METHODS, 2)},
    }
    return (
        {"sample": tasks},
        cfg,
        {
            "descriptors": dict.fromkeys(tasks, desc),
            "selected": dict.fromkeys(tasks, prior),
            "fixed": cfg["fixed"],
        },
        raw,
    )


class Decisions(unittest.TestCase):
    def test_development_ties(self):
        cfg, prior = source_dependencies()
        res = ds.sensitivity(cfg, prior)
        self.assertEqual(res["train_total"], 262)
        self.assertEqual(res["registered_total"], 262)
        self.assertEqual(res["tied_totals"], {262: 124416})
        self.assertEqual(
            [len(res["minimizing_orders"][k]) for k in p.METHODS], [6, 12, 24, 12, 6]
        )
        self.assertEqual(4 * 32 + sum(v[0] for v in res["train_costs"].values()), 276)
        self.assertEqual(res["hindsight_order"], cfg["fixed"])

    def test_resampling(self):
        z = [2, -8, 3, 1, 9]
        q = ds.contrast(z)
        rng = random.Random(881760)
        x = sorted(sum(rng.choice(z) for _ in z) for _ in range(10000))
        self.assertEqual(q["mean"], Q(7, 5))
        self.assertEqual(q["resampled"], [Q(x[249], 5), Q(x[9749], 5)])
        self.assertEqual(q["delete_one"], [Q(-2, 4), Q(15, 4)])
        self.assertEqual((q["lower"], q["equal"], q["higher"]), (1, 0, 4))

    def test_tied_and_withheld(self):
        args = mock_census()
        combined, proofs = ds.assess(*args)
        self.assertIs(combined["hypothesis_met"], False)
        self.assertTrue(combined["all_layouts_collected"])
        self.assertEqual(combined["census"]["policies"]["adaptive"]["total"], 704)
        self.assertEqual(proofs["proofs"]["mock-87"]["attaining"], list(p.METHODS))
        # All of these are outside the observed path of the tied policy.
        key = "mock-87_fold"
        trial = args[-1]["names-right"]
        q = copy.deepcopy(trial[key])
        q["routed"]["views"]["ff"]["signal_annotation"] = False
        q["routed"]["eligible"] = False
        q["issues"] = ["ff_annotation", "ineligible"]
        trial[key] = q
        combined, proofs = ds.assess(*args)
        self.assertIsNone(combined["hypothesis_met"])
        self.assertIsNone(combined["census"])
        self.assertEqual(combined["eligible"], 87)
        self.assertEqual(
            proofs["excluded"],
            {"mock-87": {"fold/names-right": ["ff_annotation", "ineligible"]}},
        )
        del trial[key]
        combined, proofs = ds.assess(*args)
        self.assertFalse(combined["all_layouts_collected"])
        self.assertIsNone(combined["hypothesis_met"])
        self.assertEqual(
            proofs["excluded"], {"mock-87": {"fold/names-right": ["missing"]}}
        )

    def test_clip_known_eligibility(self):
        a = mock_census()
        a[2]["selected"]["mock-0"]["visit"].reverse()
        with self.assertRaisesRegex(ValueError, "pre-layout order"):
            ds.assess(*a)

    def test_actual_source_binding(self):
        b = json.loads(c.BOOK.read_bytes())
        cfg, _ = source_dependencies()
        b["sample"].reverse()
        with self.assertRaisesRegex(ValueError, "programs"):
            c.issue_choices(b, cfg, {}, None)


if __name__ == "__main__":
    unittest.main()
