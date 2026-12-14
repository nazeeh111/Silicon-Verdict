"""Regression on the archived maximum reports and explicit polarity edits."""

import gzip
import json
import unittest

from ..pulses import replay as prior
from . import inventory, replay


class Pair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = prior.plans()[0]["calibration"]
        cls.old = prior.requests(cls.plan)
        for key, row in inventory.locked()["calibration"]["comparisons"].items():
            cls.plan["comparisons"][key]["chosen"]["stored"] = row["stored"]
        with gzip.open(prior.controls.BASE / "calibration-paths.json.gz") as f:
            cls.paths = json.load(f)

    def test_minimum_command_has_the_same_pins(self):
        scenes, links, query = replay.requests(self.plan)
        self.assertTrue(set(self.old[0]) <= scenes.keys())
        self.assertTrue(len(self.old[1]) < len(links))
        self.assertEqual(len(query), 2 * len({pair["min"] for pair in links.values()}))
        for key, k in self.old[1].items():
            self.assertEqual(links[key]["max"], k)
        for pair in links.values():
            x, maximum, c = query[pair["max"]]
            self.assertEqual(
                query[pair["min"]],
                (x, maximum.replace(" -path_delay max ", " -path_delay min "), c),
            )
        for k, text in self.paths.items():
            path, script, c = query[k]
            self.assertEqual(
                replay.classify(path, script, text), {"type": "max", "status": "exact"}
            )

    def test_wrong_sense_and_missing_must_not_pass(self):
        key = next(iter(self.paths))
        path, script, _ = self.old[2][key]
        minimum = script.replace(" -path_delay max ", " -path_delay min ")
        self.assertEqual(
            replay.classify(path, minimum, '{"checks":[]}')["status"], "missing"
        )
        with self.assertRaises(ValueError):
            replay.classify(path, minimum, self.paths[key])
        value = json.loads(self.paths[key])
        p = value["checks"][0]
        p["path_type"] = "min"
        z = p["source_path"][1]
        z["sv_transition"] = "v" if z["sv_transition"] == "^" else "^"
        self.assertEqual(
            replay.classify(path, minimum, json.dumps(value))["status"], "divergent"
        )
