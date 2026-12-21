"""Retained controls and rejected archive changes for the primary simulation."""

import unittest
from copy import deepcopy

from manufacturing.records import digest, formatted

from . import evidence


class RawControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.primary = evidence.load("carrytile", "tt")

    def test_sampling(self):
        p = self.primary
        self.assertEqual(
            digest(formatted(p)),
            "928cfed5261d3e0c720babf1e70dc00690fee16f6188f8b2a57dccc1a572c2d4",
        )
        self.assertEqual(p["receipt"]["pin"]["run"], "50707020512")
        self.assertEqual(
            sum(x["summary"]["rows"] for x in p["observations"].values()), 45116
        )
        self.assertEqual(
            sum(bool(x["solver_messages"]) for x in p["observations"].values()), 4
        )

    def test_edited_record(self):
        for change in (
            "layout",
            "class",
            "crossing",
            "step",
            "command",
            "omitted",
            "warning",
            "binding",
            "choice",
            "bracket",
        ):
            value = deepcopy(self.primary)
            tag = "operands-carrytile-tt-31-original-fine"
            trace = value["observations"][tag]
            if change == "layout":
                value["mode"] = "carryfliptile"
            if change == "class":
                value["physical"] = True
            if change == "crossing":
                trace["summary"]["endpoints"]["30"]["crossings_fs"][0] += 1
            if change == "step":
                value["request"]["cases"].reverse()
            if change == "command":
                value["request"]["decks"][tag] = "a" * 64
            if change == "omitted":
                del value["observations"][tag]
            if change == "warning":
                trace["solver_messages"] = ["Warning: Dynamic gmin stepping failed"]
            if change == "binding":
                value["receipt"]["manifest"]["files"].pop(
                    "audit/transient/reports/pilot.json"
                )
            if change == "choice":
                value["comparison"]["rows"][0]["selected"]["default"] = 31
            if change == "bracket":
                trace["brackets_fs"]["30"][0][0] -= 10000
            with self.subTest(change=change), self.assertRaises(ValueError):
                evidence.check(value, "carrytile", "tt")


if __name__ == "__main__":
    unittest.main()
