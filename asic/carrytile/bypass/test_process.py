"""Guard geometry, control schematics and origin against silent substitution."""

import unittest
from copy import deepcopy

from . import carrier
from . import process_check as test


class Process(unittest.TestCase):
    def test_closed_studies(self):
        for mode in carrier.stage.MODES:
            receipt, doc, sel = test.read(mode)
            self.assertEqual(doc["layouts"]["bare"]["drc"]["markers"], 4)
            self.assertEqual(doc["layouts"]["filler"]["drc"]["markers"], 0)
            for kind in ("bare", "filler"):
                checks = doc["layouts"][kind]["devices"]
                self.assertEqual(
                    {k: v["match"] for k, v in checks.items()},
                    {"reference": True, "flipflop": False, "width": False},
                )
            self.assertEqual(receipt["pin"], test.inputs()[mode])
            self.assertTrue(sel["copy"]["layers"]["M2"]["reached"])

    def test_same_dimensions_wrong_evidence(self):
        mode = carrier.stage.MODES[0]
        _, doc, sel = test.read(mode)
        _, _, other = test.read(carrier.stage.MODES[1])
        with self.assertRaisesRegex(ValueError, "selection identity"):
            test.common.validate(doc, other, carrier, mode)
        for sub, key, value, error in (
            ((), "approved", True, "evidence type"),
            (("layouts", "filler", "devices", "width"), "match", True, "fault control"),
            (("layouts", "bare", "drc"), "markers", 0, "incomplete deck"),
            (
                ("networks", "filler"),
                "gds",
                doc["streams"]["bare"],
                "extraction inventory",
            ),
        ):
            changed = deepcopy(doc)
            where = changed
            for part in sub:
                where = where[part]
            where[key] = value
            with self.assertRaisesRegex(ValueError, error):
                test.common.validate(changed, sel, carrier, mode)


if __name__ == "__main__":
    unittest.main()
