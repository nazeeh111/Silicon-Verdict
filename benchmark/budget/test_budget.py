"""Exercise the larger cohort validators against the first public tool reports."""

import copy
import functools
import json
import operator
import unittest
from unittest.mock import patch

import acquisition as a
import control
from generate import issue, populations, r


class Matches(unittest.TestCase):
    def test_older(self):
        a.validate_compatibility()
        frame, ledger = issue.verify()
        with (
            issue.toolchain(frame, ledger) as p,
            patch.object(a, "ITEMS", len(r.tasks(frame)) * 9),
        ):
            for side in a.original.STAGES:
                data = json.loads((issue.DATA / (side + ".json")).read_bytes())
                observed = a.original.validate_sheet(data, side, ledger, p)
                self.assertEqual(a.validate_sheet(data, side, ledger, p), observed)
                missing = copy.deepcopy(data)
                missing["panel"].pop()
                with self.assertRaises(ValueError):
                    a.validate_sheet(missing, side, ledger, p)
                data["panel"][0]["ideal"]["period_fs"] += 1
                with self.assertRaises(ValueError):
                    a.validate_sheet(data, side, ledger, p)
            fpga = json.loads((issue.DATA / "fpga.json").read_bytes())
            sheet = (issue.DATA / "fpga.csv").read_bytes()
            self.assertEqual(
                a.original.verify_ice(ledger, p, fpga, sheet),
                a.verify_ice(ledger, p, fpga, sheet),
            )
            fpga["trials"][0]["routes"]["11"]["fmax"][
                next(iter(fpga["trials"][0]["routes"]["11"]["fmax"]))
            ]["achieved"] *= 1.1
            with self.assertRaises(ValueError):
                a.verify_ice(ledger, p, fpga, sheet)

    def test_complement(self):
        original, new = populations()
        a0, b0 = new.values()
        parts = [[k for k in r.tasks(f)] for f in (original, a0, b0)]
        self.assertEqual([len(v) for v in parts], [32, 44, 44])
        self.assertEqual(
            set(functools.reduce(operator.iadd, parts, [])), r.FRAME.keys()
        )
        task_map = [k for k in r.order() if k not in r.tasks(original)]
        self.assertEqual(parts[1] + parts[2], task_map)
        self.assertEqual(a.ITEMS, 396)

    def test_partners(self):
        order = control.historic()["priority"]
        self.assertEqual(order, ["joint", "binary", "direct", "shared"])
        pool = {m: {"source": m} for m in r.METHODS}
        for name in ("learned", "joint"):
            pool[name] = pool["signed"]
        decision = control.allocation(pool, order)
        self.assertEqual(decision["learned"], {"second": "binary", "fallback": True})
        self.assertEqual(decision["learned"], decision["conventional"])
        self.assertEqual(
            decision["analytic"], {"second": "analytic", "fallback": False}
        )
        with self.assertRaises(ValueError):
            control.allocation(dict.fromkeys(r.METHODS, pool["signed"]), order)


class Scoring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import assess
        import budget_metrics as score
        import evidence
        import judgment

        cls.score = score
        cls.j = judgment
        frame, ledger = issue.verify()
        fpga, rows, _, before = evidence.load(frame, ledger)
        _, panels, stats = assess.evaluate(frame, fpga, rows, before)
        cls.prior = stats["sample"]
        cls.tasks = frame["sample"]
        cls.panels = {t: panels[t] for t in cls.tasks}
        order = control.historic()["priority"]
        cls.pairs = {
            t: control.allocation(ledger["programs"][t], order) for t in cls.tasks
        }
        cls.choices = {}
        for t in cls.tasks:
            c = before["choices"][t]["cost"]["mapped_fs"]
            out = cls.choices[t] = {}
            for k, entry in cls.pairs[t].items():
                pair = ["signed", entry["second"]]
                out[k] = {
                    "candidates": pair,
                    "periods_fs": [c[m] for m in pair],
                    "pick": min(pair, key=c.get),
                    "fallback": entry["fallback"],
                }
            out["five"] = {
                "candidates": list(control.CONTROLS),
                "periods_fs": [c[k] for k in control.CONTROLS],
                "pick": min(control.CONTROLS, key=c.get),
            }

    def test_registered_contrasts(self):
        d = self.score.evaluate(self.tasks, self.panels, self.pairs, self.choices)
        self.assertEqual(d["n"], 24)
        self.assertEqual(d["comparisons"], self.prior["decisions"])
        for k, v in self.prior["policies"].items():
            self.assertAlmostEqual(
                v["full_mean_regret_pct"],
                d["policies"][k]["mean_regret_pct"],
                places=12,
            )
        for other in ("analytic", "mapped_fs", "signed"):
            ref = self.prior["learned_minus"][other]["complete_cases"]
            comp = d["contrasts"]["learned_vs_" + other]
            self.assertAlmostEqual(comp["full_mean_delta_pp"], ref["mean"], places=12)
            for m in ("wins", "ties", "losses"):
                self.assertEqual(comp[m], ref[m])
        self.assertEqual(d["policies"]["pair_learned"]["fallback"], 16)
        self.assertEqual(d["ideal_disqualified"], 84)

    def test_incomplete(self):
        key = self.tasks[0]
        p = copy.deepcopy(self.panels[key])
        for row in p.values():
            row.update(target=None, mapped_limits=1)
        z = self.score.question(key, p, self.pairs[key], self.choices[key])
        self.assertFalse(z["complete"])
        self.assertIsNone(z["best_fs"])
        self.assertTrue(
            all(v["cleared_decision"] is None for v in z["partners"].values())
        )
        self.assertTrue(all(v["regret_pct"] is None for v in z["decisions"].values()))
        stats = self.score.summaries([z])["pair_learned"]
        self.assertIsNone(stats["mean_regret_pct"])
        self.assertEqual(stats["clear_only"]["abstain"], 1)
        self.assertIsNone(
            self.score.contrast([z], *self.score.PAIRS[0])["full_mean_delta_pp"]
        )

    def test_changed(self):
        name = self.tasks[-1]
        q = copy.deepcopy(self.choices[name])
        q["learned"]["periods_fs"][0] += 1
        with self.assertRaises(ValueError):
            self.score.question(name, self.panels[name], self.pairs[name], q)
        q = copy.deepcopy(self.choices[name])
        q["five"]["periods_fs"][0] += 1
        with self.assertRaises(ValueError):
            self.score.question(name, self.panels[name], self.pairs[name], q)


if __name__ == "__main__":
    unittest.main()
