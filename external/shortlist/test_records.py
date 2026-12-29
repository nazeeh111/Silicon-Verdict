"""Independent negative controls, reported means and high-leverage comparisons."""

import csv
import io
import unittest
from fractions import Fraction as Q
from unittest.mock import patch

from . import check

LABELS = (
    "Ridge",
    "Residual",
    "Nearest",
    "Median",
    "Center",
    "Training",
    "Robust",
    "Fast",
)


def ppm(value, signed=False):
    digits = round(Q(value))
    whole, part = divmod(abs(digits), 1000)
    sign = "−" if digits < 0 else "+" if signed and digits else ""
    return f"{sign}{whole:,}.{part:03d}"


def comparison_rows():
    doc = check.load("scores.json")["panels"]
    rows = []
    for name in LABELS:
        a, b = (doc[k]["rules"]["2_" + name.lower()] for k in check.PANELS)
        rows.append(
            f"| {name} | {a['misses']} | {ppm(a['proxy']['mean_ppb'])} | {ppm(a['proxy']['max_ppb'])} | {b['misses']} | {ppm(b['proxy']['mean_ppb'])} |"
        )
    ref = doc["reference"]["residual_minus_ridge"]
    for i, block in ref["dut"].items():
        rows.append(
            f"| {int(i):02d} | {block['changed']} | {block['better']} | {block['worse']} | {ppm(block['mean_ppb'], True)} | {ppm(block['without_mean_ppb'], True)} |"
        )
    return rows


class Publication(unittest.TestCase):
    def test_every_table_entry(self):
        lines = (check.HERE / "README.md").read_text().splitlines()
        observed = [
            line
            for line in lines
            if line.startswith("| ")
            and not line.startswith(("| Pair rule", "| Device"))
        ]
        self.assertEqual(observed, comparison_rows())
        text = "\n".join(lines)
        data = check.load("scores.json")
        for panel in check.PANELS:
            primary = data["panels"][panel]["residual_minus_ridge"]
            self.assertIn(ppm(primary["mean_ppb"], True) + " ppm", text)
            for name in ("center", "ridge"):
                total = data["panels"][panel]["orders_against_proxy"][name]
                self.assertEqual(total["reversed"] + total["same"], 2040)
                self.assertIn(str(total["reversed"]), text)
        ref = data["panels"]["reference"]["residual_minus_ridge"]
        self.assertEqual(
            [i for i, v in ref["supply"].items() if Q(v["without_mean_ppb"]) < 0],
            ["78"],
        )
        for key in ("max_ppb", "min_ppb"):
            self.assertIn(ppm(abs(ref[key])) + " ppm", text)
        self.assertTrue(all(Q(z["without_mean_ppb"]) > 0 for z in ref["dut"].values()))

    def test_harm_event_and_shared_winner(self):
        costs = list(csv.DictReader(io.StringIO(check.content("losses.csv").decode())))
        choices = list(
            csv.DictReader(io.StringIO(check.content("choices.csv").decode()))
        )
        menus = list(csv.DictReader(io.StringIO(check.content("menus.csv").decode())))
        outcomes = []
        for c, r in zip(choices, costs, strict=True):
            self.assertEqual((c["id"], c["dut"]), (r["id"], r["dut"]))
            if menus[int(c["id"])]["panel"] != "reference":
                continue
            delta = int(r["2_residual_loss_ppb"]) - int(r["2_ridge_loss_ppb"])
            if c["2_ridge"] == c["2_residual"] or all(
                r["best"] in c[k].split("+") for k in ("2_ridge", "2_residual")
            ):
                self.assertEqual(delta, 0)
            if delta:
                outcomes.append((c["id"], c["dut"], delta))
        self.assertEqual(len(outcomes), 10)
        self.assertEqual(sum(x[2] for x in outcomes), 63654045)
        reference_ids = [m["id"] for m in menus if m["panel"] == "reference"]
        omitted = {
            k: sum(delta for i, _, delta in outcomes if i != k) for k in reference_ids
        }
        self.assertEqual([k for k, num in omitted.items() if num < 0], ["49"])
        self.assertEqual(63654045 - omitted["49"], 74034546)
        self.assertEqual(ppm(Q(omitted["49"], 335), True), "−30.987")
        self.assertIn("−30.987 ppm", (check.HERE / "README.md").read_text())
        self.assertEqual([(i, d) for i, d, z in outcomes if z < 0], [("33", "7")])
        self.assertEqual(sum(i == "49" and z > 0 for i, _, z in outcomes), 3)

    def test_reject_digest_changes(self):
        real = check.content
        for item in check.PINS:

            def corrupted(name, target=item):
                return real(name) + (b" " if target == name else b"")

            with (
                self.subTest(item=item),
                patch.object(check, "content", side_effect=corrupted),
                self.assertRaises(ValueError),
            ):
                check.provenance()

    def test_run_order(self):
        real = check.load

        def swapped(name):
            result = real(name)
            if name == "assess-run.json":
                result["run"]["created_at"] = "2026-12-29T11:44:10Z"
            return result

        with (
            patch.object(check, "load", side_effect=swapped),
            self.assertRaisesRegex(ValueError, "run order"),
        ):
            check.provenance()

    def test_integer_ties_and_equal_scores(self):
        for n in range(-100, 101):
            v = Q(n, 2)
            self.assertEqual(check.round_even(v), round(v))
        self.assertEqual(check.winners([4, 2, 1, 1]), (2, 3))
        self.assertEqual(
            check.cost(
                list(map(Q, [2000000001, 2000000000, 2000000002, 5000000000])), (0, 2)
            ),
            (0, 1),
        )

    def test_flat_calibration(self):
        roster = {i: [1, 2, 3, 4] for i in range(5)}
        weights = check.primal(roster, 4, tuple(range(4)))
        self.assertEqual(set(weights.values()), {Q(1, 4)})
        self.assertEqual(check.estimate(roster, weights), (1, 2, 3, 4))


if __name__ == "__main__":
    unittest.main()
