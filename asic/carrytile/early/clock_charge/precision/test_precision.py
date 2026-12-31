"""Exercise exact cutoffs, exclusions and tampering on the routed cases."""

import argparse
import io
import json
import random
import unittest
from fractions import Fraction as F
from itertools import combinations
from zipfile import ZipFile

from .. import audit, monitors
from . import cli, kit, proof, replay, solve


class Limits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = replay.replay()

    def test_full_scope(self):
        self.assertEqual(len(self.data), 6)
        self.assertEqual(sum(len(a.tested) for a, _ in self.data.values()), 101)
        self.assertEqual(sum(len(b.tested) for _, b in self.data.values()), 66)
        self.assertEqual(sum(len(a.winners) for a, _ in self.data.values()), 7)
        self.assertTrue(
            all(len(b.winners) == 1 and b.best > a.best for a, b in self.data.values())
        )
        self.assertEqual(sum(b.first for _, b in self.data.values()), 823)
        for lo, hi in self.data.values():
            for stage in (lo, hi):
                self.assertLessEqual(len(stage.tested), stage.first)
                self.assertLessEqual(stage.first, stage.total)
                pool = {name for group in stage.tested for name in group}
                self.assertEqual(
                    cli.decision(stage, stage.best, pool)["status"], "zero_possible"
                )
                check = cli.decision(stage, stage.best - F(1, 10**90), pool)
                self.assertEqual(check["status"], "sign_certified")
                self.assertIn(tuple(check["wires"]), stage.winners)

    def test_unique_extra_wire_and_lower_limits(self):
        low, high = self.data[cli.CASES["direct112"]]
        self.assertEqual(
            (low.total, high.total, high.first, len(high.tested)),
            (177232627, 708930508, 809, 59),
        )
        self.assertEqual(
            set(high.winners[0]) - set(low.winners[0]), {"clknet_3_0_0_clk"}
        )
        self.assertTrue(set(high.winners[0]) > set(low.winners[0]))
        self.assertEqual(replay.fixed(low.best), "0.000580480350")
        self.assertEqual(replay.fixed(high.best), "0.031171024856")
        self.assertTrue(F("53.698") < high.best / low.best < F("53.699"))
        report = cli.report(self.data, "direct112", F(".01"), [])
        self.assertEqual(report["minimum_if_resolved"], 9)
        for e, minimum in (
            ("0.000580480350", 8),
            ("0.000580480351", 9),
            ("0.031171024856", 9),
            ("0.031171024857", None),
        ):
            self.assertEqual(
                cli.report(self.data, "direct112", F(e), [])["minimum_if_resolved"],
                minimum,
            )
        report = cli.report(self.data, "direct112", F(".031"), ["clknet_3_0_0_clk"])
        self.assertNotIn("clknet_3_0_0_clk", report["budgets"][1]["wires"])
        with self.assertRaises(ValueError):
            cli.report(self.data, "direct112", F(0), ["unknown"])

    def test_restrictions_do_not_create_false_negatives(self):
        # A larger search pruned at 0.5 never claimed completeness at 0.4.
        more = replay.Budget(2, 6, 1, {("x", "y"): F("0.51")}, 500000000)
        allowed = {"y", "z", "w"}
        self.assertEqual(cli.decision(more, F(".40"), allowed)["status"], "unresolved")
        self.assertEqual(
            cli.decision(more, F(".50"), allowed)["status"], "zero_possible"
        )
        self.assertEqual(
            cli.decision(more, F(0), {"x"})["status"], "insufficient_wires"
        )
        before = cli.decision(
            replay.Budget(1, 4, 2, {("z",): F(".45")}, None), F(".4"), allowed
        )
        after = cli.decision(more, F(".4"), allowed, before)
        self.assertEqual(after["status"], "sign_certified")
        self.assertFalse(after["exact_optimum"])
        self.assertIn("z", after["wires"])

    def test_checker_rejects_unsupported_edits(self):
        name = "carrytile-b112"
        doc = audit.read(replay.ROOT / (name + ".json.z"))[0]
        center, unit, rows, target = audit.decode(doc["changes"]["initial-bare"])
        record = audit.read(replay.HERE / "thresholds.json.z")[0]
        section = record["results"][name + "/initial-bare"]["minimum"]
        label, encoded = next(iter(section.items()))
        selected = {k: rows[k] for k in label.split(",")}
        radius, _, point = proof.recover(center, selected, target, encoded)
        self.assertEqual(
            radius / (unit * 10**9), self.data[cli.CASES["direct112"]][0].best
        )
        self.assertEqual(sum(t * point[j] for j, t in target.items()), center)
        base, word = encoded
        for bad in (
            None,
            [],
            [base[:-1], word],
            [[True, *base[1:]], word],
            [[base[1], *base[1:]], word],
            [base, "0" + word],
            [base, "1"],
            [base, format(int(word, 16) | (1 << base[0]), "x")],
        ):
            with self.assertRaises(ValueError):
                proof.recover(center, selected, target, bad)
        with self.assertRaises(ValueError):
            replay.checked(record | {"physical": True})

    def test_sign_flip(self):
        for center in (-1, 1):
            for coeff in (-2, 2):
                rows = {"a": {0: coeff}}
                value, p = solve.solve(center, 1, rows, {0: 2})
                self.assertEqual(value, F(1, 10**9))
                radius, weights, x = proof.recover(center, rows, {0: 2}, p)
                self.assertEqual(
                    (radius, weights["a"], x[0]), (1, 2 // coeff, F(center, 2))
                )
                self.assertEqual(rows["a"][0], coeff)

    def test_debit_matches_separate_price_implementation(self):
        rng = random.Random(7125)
        for i in range(35):
            rows = {
                k: {j: v for j in range(8) if (v := rng.randint(-3, 3))}
                for k in "ABCDE"
            }
            target = {j: rng.randint(-9, 9) for j in range(8)}
            unit = rng.randint(1, 3)
            cutoff = rng.randint(1, 5)
            center = rng.randrange(1, sum(map(abs, target.values())) + 1)
            need = sum(map(abs, target.values())) - center
            problem = replay.Problem("test", center, unit, rows, target, set())
            cost = {
                k: r | {8 + j: unit * cutoff} for j, (k, r) in enumerate(rows.items())
            }
            shared = monitors.gains(cost, target)
            for n in range(1, len(rows) + 1):
                first, tested = replay.screen(problem, n, cutoff)
                families = [
                    keys
                    for keys in combinations(rows, n)
                    if sum(shared[k] for k in keys) > need
                ]
                self.assertEqual(first, len(families))
                self.assertEqual(
                    tested,
                    {
                        keys
                        for keys in families
                        if sum(
                            monitors.gains({k: cost[k] for k in keys}, target).values()
                        )
                        > need
                    },
                )

    def test_kit_inventory_and_decimals(self):
        raw = kit.bundle()
        self.assertEqual(raw, kit.bundle())
        with ZipFile(io.BytesIO(raw)) as z:
            self.assertIn("clock/precision/thresholds.json.z", z.namelist())
            self.assertEqual(len(set(z.namelist())), len(z.namelist()))
            self.assertTrue(
                all(
                    ".." not in name and not name.startswith("/")
                    for name in z.namelist()
                )
            )
            self.assertEqual(
                z.read("clock/precision/thresholds.csv"), replay.table(self.data)
            )
            self.assertEqual(
                len(json.loads(z.read("clock/observers.json"))["results"]), 6
            )
            self.assertFalse(
                any(name.endswith(("generate.py", "solve.py")) for name in z.namelist())
            )
        for s in ("0.01", ".01", "1e-2"):
            self.assertEqual(cli.amount(s), F(1, 100))
        for s in ("-1", "NaN", "", "inf", "1e9000", " 3", "2%", "1/00"):
            with self.assertRaises(argparse.ArgumentTypeError):
                cli.amount(s)
