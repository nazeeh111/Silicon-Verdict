"""Do not accept a rule pass, schematic or status from the wrong stage."""

import json
import unittest
from copy import deepcopy

from .diagnostic_audit import HERE, audit, check


def read(folder, name):
    return json.loads((HERE / folder / (name + ".json")).read_bytes())


class Copies(unittest.TestCase):
    def test_archive(self):
        results = audit()
        self.assertEqual(sum(results["diagnostics"].values()), 6)
        self.assertEqual(
            results["refined"], {"accumulator_area": 0, "phase_two": 1, "dual": 1}
        )

    def test_changes(self):
        k = "accumulator_area"
        copy = read("refined", k)
        base = read("records", k)
        first = read("diagnostics", k)
        self.assertEqual(check(k, copy, base, first), 0)
        for path, replacement in (
            ("physical", True),
            ("approved", True),
            ("postfill_pex", True),
            ("rules.decision", "GO"),
            ("rules.gds", first["diagnostic"]),
            ("rules.runner_exit", 1),
            ("rules.markers", 1),
            ("rules.diagnostic_only", False),
            ("insert.length", 0),
            ("lvs.outcomes.width", True),
            ("lvs.new_pairs", "0" * 64),
            ("layers.M2.total_nm2", first["layers"]["M2"]["total_nm2"]),
            ("layers.M2.total_nm2", base["upper_nm2"] + 25),
            ("layers.M4.count", 1),
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                changed = deepcopy(copy)
                item = changed
                *dirs, name = path.split(".")
                for d in dirs:
                    item = item[d]
                item[name] = replacement
                check(k, changed, base, first)
