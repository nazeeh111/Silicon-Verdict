"""Independent checks for the frozen transfer, numerical readout and sharp hit bound."""

import json
import unittest
from copy import deepcopy
from fractions import Fraction as F
from itertools import product

from ..inputs import digest
from . import limits
from . import scoring as s


class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref = s.ingest(s.RUNS)
        cls.report = json.loads(s.REPORT.read_bytes())

    def test_independent_price(self):
        # No use of the interval solver or its prices() routine. Form the two
        # complete workloads by XOR and re-sum the original per-rail readings.
        count = 0
        for gap in (720, 180, 90):
            for names in (("sum", "product"), ("sum", "product", "majority")):
                scope = "pair" if len(names) == 2 else "menu"
                expected = "sum" if scope == "pair" else "majority"
                for corner, group in (
                    ("tt", "nominal"),
                    ("ss", "slow"),
                    ("ff", "fast"),
                ):
                    for system in [False, True]:
                        amounts = []
                        for bit, solver, integration in product(
                            [0, 1], ("trap", "gear"), [0, 1]
                        ):
                            prices = {name: F(0) for name in names}
                            for u, v, x, y in product((0, 1), repeat=4):
                                if (u ^ v ^ x ^ y) != bit:
                                    continue
                                trial = self.ref[
                                    f"{corner}-{solver}-{u}{v}-{gap * x}-{gap * y}"
                                ]["readings"]
                                for name in names:
                                    values = trial[name]["supply_aJ"]
                                    price = values["core"][integration]
                                    prices[name] += F(str(price))
                                    if system:
                                        prices[name] += F(
                                            str(values["load"][integration])
                                        ) + F(str(values["source"][integration]))
                            amounts.append(
                                (prices[expected] - min(prices.values())) / 8000
                            )
                        where = "system" if system else "core"
                        entry = self.report["scores"][
                            f"{where}/{group}/{gap}/{scope}/schematic"
                        ]
                        self.assertEqual(max(amounts), F(entry["policy_loss_fJ"]))
                        self.assertEqual(
                            entry["passed"],
                            not (gap == 90 and group == "slow" and scope == "pair"),
                        )
                        count += 1
        self.assertEqual(count, 36)

    def test_guard_tampering(self):
        entries = list(self.ref.values())
        for rows in [entries[:-1], entries + [entries[-1]]]:
            with self.assertRaises(ValueError):
                s.inventory(rows)
        a = entries[0]
        for change in (
            {"points": 1},
            {"ngspice": "42"},
            {"deck_sha256": "1" * 64},
            {"data_sha256": entries[1]["data_sha256"]},
        ):
            with self.assertRaises(ValueError):
                s.inventory([a | change] + entries[1:])
        b = deepcopy(a)
        b["readings"]["sum"]["supply_aJ"]["core"][0] += 600
        with self.assertRaises(ValueError):
            s.validate(b)

    def test_archive(self):
        self.assertEqual(digest(s.prior.FORECAST_FILE.read_bytes()), s.FORECAST)
        self.assertEqual(digest(s.RUNS.read_bytes()), self.report["simulations_sha256"])
        self.assertEqual(self.report["measurements"], 0)
        self.assertEqual(len(self.report["diagnostic"]), 36)
        self.assertEqual(
            sum(r["passed"] for r in self.report["diagnostic"].values()), 36
        )
        for name, passes, n in [
            ("settled", 3, 6),
            ("old_difference", 3, 3),
            ("full_swing", 6, 6),
            ("schematic", 6, 6),
        ]:
            results = [
                r
                for k, r in self.report["scores"].items()
                if k.startswith("core/nominal/") and k.endswith("/" + name)
            ]
            self.assertEqual(
                (sum(v["passed"] for v in results), len(results)), (passes, n)
            )

    def test_all_workloads_certificate(self):
        model = limits.Guard(limits.rows(self.ref), s.BUDGET)
        for scenario, losses in model.table.items():
            if scenario.split("/")[2] != "ss":
                self.assertLess(max(losses.values()), 0)
            for key, cost in losses.items():
                if cost > 0:
                    self.assertTrue(scenario.split("/")[1:3] == ["90", "ss"])
                    self.assertTrue(key.endswith("10") and key[:2] != "11")
        mask = "**01"
        self.assertEqual(model.require_hits(mask, 43), 1)
        self.assertEqual(model.require_hits(mask, 44), 2)
        exact = limits.certificate(model)
        self.assertEqual(exact["best_patterns"][2], {"masks": [mask], "limit": 43})
        # Independent verification of the one-hit limit for every individual label.
        # The singletons imply the answer for every union, including non-cubes.
        for key, n in exact["singletons"].items():

            def works(length, word=key):
                return all(
                    row[word] + (length - 1) * max(row.values()) <= length * s.BUDGET
                    for row in model.table.values()
                )

            self.assertFalse(works(n + 1))
            if n:
                self.assertTrue(works(n))
        self.assertEqual(
            {k for k, n in exact["singletons"].items() if n >= 43},
            {"0001", "0101", "1001", "1101"},
        )

    def test_exact_failure_44(self):
        # Same 44-event table at two conditions. It defeats EVERY fixed
        # circuit under the prescribed 0.05 fJ criterion.
        for n in (43, 44):
            eligible = set(s.prior.STYLES)
            for corner in ("ss", "tt"):
                read = self.ref
                terms = [
                    (1, read[f"{corner}-gear-00-0-90"]),
                    (n - 1, read[f"{corner}-gear-10-90-0"]),
                ]
                costs = {
                    design: sum(
                        m
                        * sum(
                            F(str(e[1]))
                            for e in row["readings"][design]["supply_aJ"].values()
                        )
                        for m, row in terms
                    )
                    / (n * 1000)
                    for design in s.prior.STYLES
                }
                eligible &= {
                    name
                    for name, value in costs.items()
                    if value - min(costs.values()) <= s.BUDGET
                }
            self.assertEqual(eligible, {"majority"} if n == 43 else set())

    def test_synthetic_small_reference(self):
        rows = [
            ("a", {"00": -6, "01": 1, "10": 5, "11": -1}),
            ("b", {"00": -9, "01": 3, "10": 4, "11": -1}),
        ]
        guard = limits.Guard(rows, F(2))
        for p in ("**", "0*", "00", "*1", "11", "01"):
            for n in (1, 2, 3, 4):
                for m in range(n + 1):
                    candidates = [
                        seq
                        for seq in product(("00", "01", "10", "11"), repeat=n)
                        if sum(
                            all(u == "*" or u == v for u, v in zip(p, s)) for s in seq
                        )
                        >= m
                    ]
                    worst = max(
                        F(sum(r[z] for z in seq), n)
                        for _, r in rows
                        for seq in candidates
                    )
                    self.assertEqual(F(guard.extremum(p, n, m)["delta_fJ"]), worst)
                    needed = guard.require_hits(p, n)
                    self.assertEqual(worst <= 2, needed is not None and m >= needed)
