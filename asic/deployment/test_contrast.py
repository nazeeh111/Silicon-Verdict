"""Adversarial checks at the measurement allowance and with swapped logical labels."""

import copy
import unittest

from . import contrast as c
from . import panel as p
from . import test_panel


def fixture(gap=50_001, reference=40_000, swap=False):
    arms, _ = test_panel.known()
    before = {}
    layout = {}
    for name, arm in arms.items():
        arm.update(
            cost={k: [2, 3] for k in p.TOOLS}, order={k: "first" for k in p.TOOLS}
        )
        before[name] = {**arm, "cost_fs": [112000, 110000], "predicted": "second"}
    for side in p.SIDES:
        assigned = {str(k): v for k, v in p.assignments(arms, side).items()}
        values = {}
        for key, v in assigned.items():
            is_later = int((v["role"] == "second") != (swap and side == "exchange"))
            values[key] = 130000 + is_later * gap + v["copy"]
        setup = {
            "bank_fs": values,
            "ceiling_fs": reference,
            "reference_fs": {"1": reference, "14": 10000},
        }
        path = {"common": {"count": 0}, "lanes": {k: {"count": 7} for k in assigned}}
        limits = {k: {v: path for v in c.CORNERS} for k in p.ARMS}
        layout[side] = {
            "side": side,
            "assembly": assigned,
            "approved": False,
            "physical": False,
            "corners": {k: copy.deepcopy(setup) for k in c.CORNERS},
            "paths": {"limiting": limits},
        }
    return {"arms": arms}, {"questions": before}, layout


class Contrasts(unittest.TestCase):
    def test_strict(self):
        result = c.evaluate(*fixture())
        self.assertEqual(result["primary_per_assignment"]["isolated"]["reversed"], 6)
        for label, section in result["comparisons"].items():
            self.assertIn(label, p.ARMS)
            self.assertEqual(section["radius_25_ps"], "first")
            self.assertEqual(section["least_separation_fs"], 50001)
            self.assertEqual(section["least_control_margin_fs"], 90001)
            self.assertEqual(section["qualified_limiting_rows"], 24)
            first = section["designs"]["base"]["tt"]
            self.assertEqual(first["change_in_loss_fs"]["isolated"], 50001)
            self.assertEqual(first["change_in_loss_fs"]["ticks"], -2000)
            self.assertEqual(first["periods_fs"], [130002, 180003])
            self.assertEqual(first["common_words"], 0)

    def test_exact_allowance(self):
        for args in ({"gap": 50000}, {"reference": 80001}, {"swap": True}):
            result = c.evaluate(*fixture(**args))
            for row in result["comparisons"].values():
                self.assertEqual(row["radius_25_ps"], "withheld")
        tied = c.evaluate(*fixture(gap=0))
        self.assertEqual(tied["primary_per_assignment"]["isolated"]["tie"], 6)

    def test_swap(self):
        result = c.evaluate(*fixture(swap=True))
        self.assertEqual(result["strict_assignment_reversals"], 3)
        record = result["comparisons"]["ordinary"]["designs"]
        self.assertEqual(record["base"]["tt"]["copies"][1]["lanes"], [5, 4])
        self.assertEqual(record["exchange"]["tt"]["copies"][1]["lanes"], [4, 5])
        self.assertEqual(record["exchange"]["tt"]["delta_fs"], 50001)

    def test_missing_prediction(self):
        doc, prior, data = fixture()
        prior["questions"]["ordinary"].update(
            cost_fs=[None, 110000], predicted="withheld"
        )
        report = c.evaluate(doc, prior, data)
        row = report["comparisons"]["ordinary"]["designs"]["exchange"]["tt"]
        self.assertIsNone(row["loss_fs"]["isolated"])
        self.assertIsNone(row["change_in_loss_fs"]["ticks"])
        self.assertEqual(report["primary_per_assignment"]["isolated"]["withheld"], 2)
        data["exchange"]["assembly"]["3"]["role"] = "second"
        with self.assertRaisesRegex(ValueError, "lane positions"):
            c.evaluate(doc, prior, data)

    def test_local_clearance(self):
        doc, prior, data = fixture()
        corner = data["exchange"]["corners"]["ss"]
        corner["bank_fs"]["5"] = 35000
        row = c.evaluate(doc, prior, data)["comparisons"]["ordinary"]
        self.assertEqual(row["least_control_margin_fs"], -5000)
        self.assertEqual(row["radius_25_ps"], "withheld")


if __name__ == "__main__":
    unittest.main()
