"""Validate the sealed hypotheses, reference wiring and score without a target run."""

import ast
import json
import unittest
from fractions import Fraction as F
from itertools import product
from pathlib import Path

from ..decision import margins
from ..inputs import digest, inputs
from ..models import library
from ..switches import logic_tables, verify_preview
from . import preview, prior, reference


class StaticTests(unittest.TestCase):
    def test_equivalent(self):
        for a, b, u, v in product((0, 1), repeat=4):
            for name in prior.STYLES:
                self.assertEqual(
                    prior.logic(name, a, b, u, v)["y"], int(a + b + u * v >= 2)
                )
        models = inputs()
        table = logic_tables(models)
        lib = library(models, preview.TYPES)
        deck = preview.render(lib, 1720, 1000)[0]
        verify_preview(deck, table)
        broken = deck.replace("xsum11j sum11p one one", "xsum11j sum11p one zero")
        self.assertNotEqual(deck, broken)
        with self.assertRaises(ValueError):
            verify_preview(broken, table)

    def test_no_forecast_in_reference(self):
        source = Path(reference.__file__).read_text()
        names = [
            n.module
            for n in ast.walk(ast.parse(source))
            if isinstance(n, ast.ImportFrom)
        ]
        self.assertTrue(
            set(names).isdisjoint({"prior", "preview", "scoring", "menu", "decision"})
        )
        plan = reference.plan_only()
        self.assertEqual(len(plan), 240)
        self.assertEqual(
            digest(json.dumps(plan, sort_keys=True).encode()),
            "dfa2761371559e16d75aeb8d5857f3a67d0678eb6c553ca3c382430cb82b26e1",
        )

    def test_controls(self):
        # Every full primary history is fixed by UVXY at fixed gap and corner.
        # In both populations every projection onto any three coordinates occurs once.
        first, second = map(prior.balance, [0, 1])
        self.assertEqual(margins(first), margins(second))
        self.assertEqual(set(margins(first).values()), {1})
        self.assertTrue(all(first[s] + second[s] == 1 for s in first))
        self.assertEqual(len(list(prior.frame())), 7)
        self.assertEqual(
            sum(
                sum(rows[0].values())
                for name, rows in prior.frame()
                if name != "balanced"
            ),
            30,
        )

    def test_wrong_reference_load(self):
        d, s = reference.surface("ss", "trap", "00", 180, 180, "* topology only")
        self.assertEqual(d.count(" 0 3f\n"), 6)
        self.assertEqual(d.count(" 0 2.5f\n"), 6)
        self.assertEqual(d.count(" 0 2f\n"), 12)
        self.assertEqual(d.count(" 0 1.5f\n"), 14)
        self.assertEqual(len(s), len(set(s)))
        self.assertEqual(d.count("meas tran "), 9)
        self.assertIn(".temp 85", d)
        for stale in (
            d.replace("xmajorityw u v", "xmajorityw u u"),
            d.replace("xsumr2 nsumy", "xsumr2 nsumg"),
        ):
            self.assertNotEqual(stale, d)
            with self.assertRaises(ValueError):
                reference.connectivity(stale, logic_tables(inputs()))

    def test_unseen_policy(self):
        a, b = prior.balance(0), prior.balance(1)
        h = margins(a)
        model = {"left": a, "right": b}
        policy = prior.reduce_policy(h, model)
        self.assertEqual(policy["status"], "count")
        self.assertEqual(len(policy["count_events"]), 3)
        self.assertEqual(prior.selected(h, model, policy, a), ["right"])
        self.assertEqual(prior.selected(h, model, policy, b), ["left"])
        model["other"] = {k: F(1, 30) for k in a}
        self.assertEqual(prior.reduce_policy(h, model)["eligible"], ["other"])
