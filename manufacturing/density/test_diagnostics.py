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
        self.assertEqual(results["local"], {"phase_two": 0, "dual": 1})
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

    def test_history(self):
        key = "dual"
        origin = read("records", key)
        prior = read("refined", key)
        for bad in ("seed", "schedule", "count", "score", "gap"):
            trial = read("local", key)
            m = trial["layers"]["M2"]
            if bad == "seed":
                m["seed"] = "1" * 64
            elif bad == "schedule":
                m["updates"] = m["updates"][:-1]
            elif bad == "count":
                m["updates"][1][3] = 1
            elif bad == "score":
                m["updates"][1][-1] = 0
            else:
                trial["rules"]["markers"] = 0
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check(key, trial, origin, prior)

    def test_tighter(self):
        from .conservative import verify

        baseline = read("records", "accumulator_area")
        trial = read(".", "conservative")["accumulator_area"]
        verify("accumulator_area", baseline, trial)
        for name, value in [
            ("upper_nm2", baseline["upper_nm2"]),
            ("decision", "inconclusive"),
            ("parameters_um", {}),
        ]:
            with self.subTest(item=name), self.assertRaises(ValueError):
                verify("accumulator_area", baseline, dict(trial, **{name: value}))
