"""Counterexamples for card scope, round trips and replay identity."""

import unittest
from copy import deepcopy

from . import audit, spice, twins


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = audit.read()

    def test_cross_machine(self):
        stats = audit.validate(self.doc)
        self.assertEqual(stats["global"]["unique_vectors"], 3)
        self.assertEqual(stats["default"]["unique_vectors"], 1)
        self.assertEqual(
            stats["local"]["spreads_fs"], [[2129, 5961], [8002, 1857], [9205, 6603]]
        )

    def test_bad_repeat(self):
        for attack in ("trace", "seed", "wave", "identity", "partial", "alias"):
            copy = deepcopy(self.doc)
            data = copy["repeat"]["observations"]
            point = data["local"][1]
            if attack == "trace":
                point["trace"] = "0" * 64
            if attack == "seed":
                point["seed"] = True
            if attack == "wave":
                point["wave_hash"] = "0" * 64
            if attack == "identity":
                copy["startup"]["record"]["manifest"]["conclusion"] = "success"
            if attack == "partial":
                data["global"].pop()
            if attack == "alias":
                data["local"] = data["nominal"]
            with self.subTest(attack=attack), self.assertRaises(ValueError):
                audit.validate(copy)

    def test_failed_attempts_are_failures(self):
        with self.assertRaisesRegex(ValueError, "repeated draw"):
            twins.classify(self.doc["startup"]["observations"])
        self.assertNotIn("observations", self.doc["option"])
        doc = deepcopy(self.doc)
        doc.pop("startup")
        with self.assertRaises(ValueError):
            audit.validate(doc)

    def test_reused_draws(self):
        copy = deepcopy(self.doc["both"]["observations"])
        for variant in ("global", "local"):
            for row in copy[variant]:
                row["delays_fs"] = copy[variant][0]["delays_fs"]
        report = twins.classify(copy)
        self.assertFalse(
            report["global"]["conditions_met"] or report["local"]["conditions_met"]
        )

    def test_setup(self):
        for invalid in (True, 0, -1, 2**31, 1.5):
            with self.assertRaises(ValueError):
                spice.startup(invalid)
        for seed in twins.SEEDS:
            core = spice.seeded("chip\n.temp 25\n.end\n", seed)
            self.assertEqual(core.splitlines()[1], f".option seedinfo seed={seed}")
            self.assertIn(f"setseed {seed}\n", spice.startup(seed))
            with self.assertRaises(ValueError):
                spice.seeded(core, seed)
            for opt in (".option seed=4", " .OPTIONS reltol=1e-4 Seed =1", "setseed 2"):
                with self.assertRaisesRegex(ValueError, "seed already present"):
                    spice.seeded("test\n" + opt + "\n.end", seed)
