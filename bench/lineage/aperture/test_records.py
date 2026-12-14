"""Each invalid or absent input must count against the six-case denominator."""

import json
from unittest import TestCase

from . import records as r


class Protocol(TestCase):
    def setUp(self):
        self.forecast = json.loads(r.predict.BASE.read_bytes())
        self.arms = self.forecast["trials"]
        self.mock = {}
        for c, k in r.SAMPLES:
            rows = {}
            for arm, case in self.arms.items():
                bits = (
                    [case["new"]] * 4
                    if k in ("wide", "initial")
                    else case["corner"][c]["bits"]["all_new"].copy()
                )
                rows[arm] = {
                    "bits": bits,
                    "delay_ps": [1000, 1000, 1100, 1100],
                    "state": "qualified",
                }
            self.mock[c + "/" + k] = rows

    def report(self):
        return r.evaluate(self.mock, self.forecast)

    def test_denominator(self):
        z = self.report()
        self.assertTrue(z["complete"])
        self.assertFalse(z["physical"])
        self.assertEqual(z["eligible"], 6)
        self.assertEqual(z["scores"]["all_new"], {"cells_of_6": 6, "bits_of_24": 24})
        self.assertEqual(z["scores"]["guarded"]["bits_of_24"], 12)
        self.mock["ss/center"]["graph"]["state"] = "unqualified"
        self.assertEqual(
            self.report()["scores"]["all_new"], {"cells_of_6": 5, "bits_of_24": 20}
        )

    def test_missing_cell(self):
        for key in list(self.mock):
            old = self.mock.pop(key)
            x = self.report()
            self.assertFalse(x["complete"])
            self.assertIsNone(x["scores"])
            self.mock[key] = old

    def test_guard(self):
        self.mock["tt/wide"]["conventional"]["bits"][0] ^= 1
        self.assertEqual(
            self.report()["cases"]["conventional/tt"]["reason"], "wide guard"
        )

    def test_numerical(self):
        self.mock["ff/fine"]["graph"]["bits"][1] ^= 1
        self.assertEqual(
            self.report()["cases"]["graph/ff"]["reason"],
            "unstable numerical classification",
        )
        self.mock["tt/initial"]["graph"]["delay_ps"][3] += 5.001
        self.assertFalse(self.report()["cases"]["graph/tt"]["eligible"])
        self.mock["ss/initial"]["graph"]["delay_ps"][3] += 5
        self.assertTrue(self.report()["cases"]["graph/ss"]["eligible"])

    def test_initialization_signs(self):
        for vals in (
            [2001, 2010, 2002, 2009],
            [2001, 2010, 2001, 2009],
            [2001, 2010, 2000, 2011],
        ):
            self.mock["tt/wide"]["graph"]["delay_ps"] = [2001, 2010, 2000, 2009]
            self.mock["tt/initial"]["graph"]["delay_ps"] = vals
            self.assertEqual(
                self.report()["cases"]["graph/tt"]["reason"],
                "initialization changed the order",
            )
        self.mock["tt/initial"]["graph"]["delay_ps"] = [2006, 2010, 2000, 2009]
        self.mock["tt/center"]["graph"]["delay_ps"] = [10, 20, 11, 21]
        self.mock["tt/fine"]["graph"]["delay_ps"] = [10, 20, 9, 21]
        trial = self.report()["cases"]["graph/tt"]
        self.assertTrue(trial["eligible"])
        self.assertEqual(trial["integration"]["signs"], [[1, 1], [-1, 1]])
        self.assertEqual(trial["movement_ps"], 5)

    def test_input_name(self):
        path = "graph/ss/shift"
        row = {
            "model": {"arm": "graph", "corner": "ss", "which": "shift"},
            "record": {"input_sha256": "a" * 64},
            "observations": {},
        }
        self.assertNotEqual(r.decks.inputs()[path]["deck"], "a" * 64)
        with self.assertRaisesRegex(ValueError, "wrong circuit"):
            r.accepted_fields(row, self.arms["graph"], "graph", "ss", "shift")
