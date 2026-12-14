"""Re-evaluate both reports directly using closed uncertainty intervals."""

import json
from itertools import product
from decimal import Decimal
import unittest

from manufacturing import monitor
from . import export, physical


def fs(x):
    return int(Decimal(str(x)) * 1000)


class Devices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.after = monitor.validated()
        cls.before = {
            name: json.loads(builder.PUBLIC.read_bytes())
            for name, builder in physical.TRIALS.items()
        }
        cls.records = json.loads((monitor.STORE / "study.json").read_bytes())["cases"]
        cls.report = json.loads(physical.RESULT.read_bytes())
        cls.display = export.assemble(cls.after)

    def test_all_cells(self):
        self.assertEqual(len(self.display["tasks"]), 4)
        for name, driver, c in product(
            self.before, ("binary", "johnson"), ("ff", "tt", "ss")
        ):
            report = (self.after if driver == "johnson" else self.before)[name]
            for index, task in enumerate(report["tasks"]):
                (info,) = [v for v in self.display["tasks"] if v["key"] == task]
                first = index * 6 + 2
                self.assertEqual(first, info["first"])
                for mode in ("held", "reg"):
                    values = report["timing"][c][mode]
                    limits = {k: fs(t["max"]) for k, t in values["paths_ps"].items()}
                    req = [limits.pop("capture_%02d" % i) for i in range(2, 14)]
                    cell = info[driver][mode][c]
                    self.assertEqual(len(limits), 20)
                    self.assertEqual(cell["lanes"], req[first - 2 : first + 4])
                    self.assertEqual(cell["control"], max(limits.values()))
                    self.assertEqual(cell["control"], limits[cell["role"]])

    def test_every_comparison(self):
        for report in self.records.values():
            for sweep in report["paired"]:
                mode = sweep["endpoint"]
                r = sweep["radius_ps"] * 1000
                for method in ("binary", "johnson"):
                    complete = []
                    for table, point in sweep["contrasts"].items():
                        task, arm = table.split("/")
                        (info,) = [v for v in self.display["tasks"] if v["key"] == task]
                        pos = 1 if arm == "conventional" else 2
                        allowed = True
                        votes = set()
                        for v in info[method][mode].values():
                            t = v["lanes"]
                            above = [x - r > v["control"] + r for x in t]
                            allowed = allowed and all(above)
                            for a, b in ((0, pos), (5, 5 - pos)):
                                if above[a] and above[b] and t[a] + r < t[b] - r:
                                    votes.add("direct")
                                elif above[a] and above[b] and t[b] + r < t[a] - r:
                                    votes.add(arm)
                                else:
                                    votes.add(None)
                        answer = next(iter(votes)) if len(votes) == 1 else None
                        self.assertEqual(answer, point[method])
                        if allowed:
                            complete.append(task)
                    self.assertEqual(set(complete), set(sweep["complete_" + method]))

    def test_totals(self):
        for mode in ("held", "reg"):
            for radius, decided in [(0, 4), (25, 3), (50, 2)]:
                rows = [
                    row
                    for v in self.records.values()
                    for row in v["paired"]
                    if row["endpoint"] == mode and row["radius_ps"] == radius
                ]
                self.assertEqual(len(rows), 2)
                self.assertEqual([r["complete_bank_change"] for r in rows], [2, 2])
                all_pairs = [t for r in rows for t in r["contrasts"].values()]
                self.assertEqual(len(all_pairs), 8)
                self.assertTrue(
                    all(
                        v["binary"] is None and v["reversal"] is None for v in all_pairs
                    )
                )
                self.assertEqual(
                    sum(v["johnson"] is not None for v in all_pairs), decided
                )


if __name__ == "__main__":
    unittest.main()
