"""Exercise the extra comparison using already published process results."""

import copy
import unittest

from manufacturing.panels.full_setback import verify_control as previous
from manufacturing.records import digest

from . import carrier, overlay


class Comparison(unittest.TestCase):
    def setUp(self):
        doc, geo, _ = previous.load()
        previous.validate(doc, geo)
        self.prior = {
            "inventory": doc["layouts"]["bare"]["inventory"],
            "devices": {k: v["devices"] for k, v in doc["layouts"].items()},
            "drc": {k: v["drc"] for k, v in doc["layouts"].items()},
            "pex": copy.deepcopy(doc["networks"]),
        }
        # Reuse an unchanged identity only to test report validation.
        for key in ("layouts", "networks", "streams"):
            doc[key]["expanded"] = copy.deepcopy(doc[key]["bare"])
        self.report = doc

    def test_unchanged_copy(self):
        self.assertEqual(digest(overlay.RECORD.read_bytes()), carrier.SELECTION)
        lookup = carrier.compare(self.report, self.prior)
        self.assertEqual(lookup["bare"], lookup["expanded"])
        self.assertTrue(lookup["expanded"]["network"]["bare"]["identical_spice_text"])
        self.assertEqual(lookup["bare"]["layout"]["filler"]["markers"], 1)

    def test_missing_device_control(self):
        del self.report["layouts"]["expanded"]["devices"]["width"]
        with self.assertRaisesRegex(ValueError, "control"):
            carrier.compare(self.report, self.prior)

    def test_false_area_pass(self):
        self.report["layouts"]["filler"]["drc"]["markers"] = 0
        with self.assertRaisesRegex(ValueError, "DRC"):
            carrier.compare(self.report, self.prior)

    def test_disconnected_stream(self):
        self.report["networks"]["expanded"]["gds"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "extraction"):
            carrier.compare(self.report, self.prior)


if __name__ == "__main__":
    unittest.main()
