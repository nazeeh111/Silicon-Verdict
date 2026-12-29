"""Independent oracles for shared forecasts and unit-sensitive presentation."""

import ast
import io
import json
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from fractions import Fraction as Q
from itertools import product

from manufacturing.panels import extract

from . import bounds as b
from . import evaluate


class DecisionLimits(unittest.TestCase):
    def test_search_every_integer_forecast(self):
        # Piecewise linear error reaches its minimum at an observed integer.
        # Include a one-sided decision even for zero and one-signed panels.
        for n in range(1, 5):
            for xs in product((-3, -1, 0, 2), repeat=n):
                trial = []
                for p in range(-4, 4):
                    wrong = [abs(x) for x in xs if (x > 0) != (p > 0) and x]
                    trial.append(
                        (
                            sum(abs(x - p) for x in xs),
                            sum(wrong),
                            len(wrong),
                        )
                    )
                self.assertEqual(
                    b.optimum(xs),
                    {
                        name: Q(min(row[i] for row in trial), n)
                        for i, name in enumerate(
                            ("mae_fs", "selectable_excess_fs", "wrong_mass")
                        )
                    },
                )

    def test_whole_choice_and_per_class_are_different(self):
        # Compare every assignment to the two orders and two classes.
        rows = {
            key: {0: a, 1: c}
            for key, (a, c) in zip(
                b.LABELS,
                [(9, -3), (5, -1), (-1, 7), (2, -3), (-6, 1), (7, -8)],
                strict=True,
            )
        }
        mass = {0: Q(1, 3), 1: Q(2, 3)}
        values = b.group_floor(rows, mass, b.GROUPS["order_known"])
        for separate in (False, True):
            costs = []
            classes = (0, 1) if separate else (0,)
            for decisions in product((-1, 1), repeat=2 * len(classes)):
                d = dict(zip(product(b.f.ORDERS, classes), decisions, strict=True))
                loss = 0
                for (order, _), r in rows.items():
                    if separate:
                        loss += sum(mass[k] * max(0, r[k] * d[order, k]) for k in r)
                    else:
                        loss += max(0, sum(r[k] * mass[k] for k in r) * d[order, 0])
                costs.append(Q(loss, 6))
            key = "selectable_excess_fs" if separate else "whole_excess_fs"
            self.assertEqual(min(costs), values[key])
        self.assertNotEqual(values["selectable_excess_fs"], values["whole_excess_fs"])

    def test_strict_margins_and_ties(self):
        left = dict(enumerate((-50000, -50001, 0, 51000)))
        right = dict(enumerate((60000, 61000, 90000, 66000)))
        report = b.paired(left, right, dict.fromkeys(left, Q(1, 4)))
        self.assertEqual(report["class_switch_mass"], "1/2")
        self.assertEqual(report["strict_switch_mass"], "1/4")
        self.assertTrue(report["opposite_means"])
        self.assertFalse(report["strict_opposite_means"])

    def test_public_data_and_mutations(self):
        rows = (b.HERE / "classes.csv").read_bytes().splitlines(keepends=True)
        self.assertEqual(len(b.read(b"".join(rows))), 1188)
        for bad in [rows[:-1], rows + [rows[-1]]]:
            with self.assertRaises(ValueError):
                b.read(b"".join(bad))
        for column in (4, 9, 11, 12, 15):
            altered = rows.copy()
            cells = altered[1].split(b",")
            cells[column] = b"999999999" + (b"\n" if column == 15 else b"")
            altered[1] = b",".join(cells)
            with self.assertRaises(ValueError):
                b.read(b"".join(altered))
        out = b.report()
        self.assertEqual(out, json.loads((b.HERE / "limits.json").read_bytes()))
        self.assertIs(out["prospective"], False)
        self.assertIs(out["physical"], False)
        self.assertEqual(out["measurements"], 0)


class UnitDisplay(unittest.TestCase):
    def test_ps_keys_preserve_fs_data(self):
        totals = {"mae_fs": "50000", "selectable_excess_fs": "5/2", "wrong_mass": "1/8"}
        sample = {
            "layouts": {},
            "hypotheses": {},
            "totals": {"tt/uniform": {"rules": {"fixture": dict(totals)}}},
        }
        output = io.StringIO()
        with redirect_stdout(output):
            evaluate.show(sample)
        line = output.getvalue().splitlines()[-1]
        self.assertEqual(
            ast.literal_eval(line.removeprefix("fixture ")),
            {"mae_ps": 50, "selectable_excess_ps": 0.0025, "wrong_mass": 0.125},
        )
        self.assertEqual(sample["totals"]["tt/uniform"]["rules"]["fixture"], totals)

    def test_capacitance_units_and_signed_sum(self):
        for token in ("1e-15", "1e-12m", "1e-9u", "1e-6n", ".001P", "1F", "1000a"):
            self.assertEqual(extract.femto(token), Decimal(1))
        case = {"bare": ({}, {"1.25p": 2, "-25f": 3, "1000a": 1})}
        self.assertEqual(
            Decimal(extract.quantify(case)["bare"]["sum_fF"]), Decimal(2426)
        )
        with self.assertRaises(ValueError):
            extract.femto("10ps")
