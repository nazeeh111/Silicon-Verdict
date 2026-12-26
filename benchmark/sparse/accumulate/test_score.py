"""Recompute the published scores straight from the ten setup slacks per view."""

import csv
import json
import unittest
import zlib
from collections import Counter
from copy import deepcopy
from itertools import combinations, product
from pathlib import Path

from . import placement, score

HERE = Path(__file__).resolve().parent
ROOT = HERE / "records"
VIEWS = tuple(product(("tt", "ss", "ff"), ("left", "right")))
GROUPS = {
    "free": (0, 1, 2, 3, 4, 5),
    "corner": (0, 0, 1, 1, 2, 2),
    "side": (0, 1, 0, 1, 0, 1),
    "shared": (0,) * 6,
}


def csv_rows(name):
    with (ROOT / name).open(newline="") as f:
        return list(csv.DictReader(f))


def raw(stem):
    return json.loads(zlib.decompress((ROOT / (stem + ".json.z")).read_bytes()))


def loss(data, j):
    # Independently enumerate every pair. Avoid using stored column minima.
    return max(
        x - y for rival in data.values() for x, y in zip(data[j], rival, strict=True)
    )


def constraint_rows(table, keys, a, b):
    """Relax each B comparison separately via its L1 support function.

    This upper bound permits an entirely different error vector for each
    inequality. Published witnesses must attain it with a *single* vector.
    """
    rows = []
    for k, c in product(table, range(6)):
        limits = {}
        for j, d in product(table, range(6)):
            pos = Counter([keys[a, c], keys[j, d]])
            pos.subtract([keys[k, c], keys[b, d]])
            magnitude = sum(map(abs, pos.values()))
            intercept = 4 * (table[a][c] - table[k][c] - table[b][d] + table[j][d])
            limits[magnitude] = min(limits.get(magnitude, intercept), intercept)
        rows.append(list(limits.items()))
    return lambda r: max(min(i + m * r for m, i in row) for row in rows)


class Prospective(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.forecast = json.loads((HERE / "predictions.json").read_bytes())
        cls.summary = json.loads((ROOT / "summary.json").read_bytes())
        cls.placements = {k: v for s in "abc" for k, v in raw(s)["results"].items()}
        cls.tasks = {r["task"]: r for r in csv_rows("tasks.csv")}
        cls.times = {
            k: [
                max(20_000_000 - x for x, _ in obs["sides"][s]["views"][c]["setup"])
                for c, s in VIEWS
            ]
            for k, obs in cls.placements.items()
        }
        cls.tables = {
            t: {k: cls.times[k] for k in task["jobs"]}
            for t, task in cls.forecast["tasks"].items()
        }

    def test_every_endpoint_and_choice(self):
        self.assertEqual(len(self.tasks), 24)
        self.assertEqual(len(self.placements), 190)
        csv_data = csv_rows("timing.csv")
        self.assertEqual(len(csv_data), 190)
        for row in csv_data:
            j = row["job"]
            self.assertEqual([int(row[f"{c}_{s}_fs"]) for c, s in VIEWS], self.times[j])
            for c, s in VIEWS:
                v = self.placements[j]["sides"][s]["views"][c]
                self.assertEqual(len(v["setup"]), 10)
                self.assertEqual(len(v["hold"]), 10)
                self.assertTrue(v["signal_annotation"])
                self.assertEqual(v["limit_violations"], 0)
                self.assertGreaterEqual(min(x for x, _ in v["hold"]), 0)
        totals = Counter()
        delta = []
        for task, table in self.tables.items():
            row = self.tasks[task]
            votes = self.forecast["tasks"][task]["votes"]
            worst = {j: loss(table, j) for j in table}
            best = min(worst.values())
            self.assertEqual(int(row["oracle_fs"]), best)
            self.assertEqual(
                set(row["optimal_jobs"].split()),
                {k for k, v in worst.items() if v == best},
            )
            for rule, vote in votes.items():
                j = vote["chosen"]
                self.assertEqual(row[rule], j)
                self.assertEqual(int(row[rule + "_fs"]), worst[j])
                self.assertEqual(int(row[rule + "_excess_fs"]), worst[j] - best)
                totals[rule] += worst[j]
            delta.append(worst[row["mapped"]] - worst[row["fitted"]])
        self.assertEqual(
            totals, {k: x["sum_fs"] for k, x in self.summary["policies"].items()}
        )
        self.assertEqual(
            (sum(delta), delta.count(0), min(delta), max(delta)), (179428, 20, 0, 92535)
        )
        self.assertEqual((totals["mapped"], totals["fitted"]), (625628, 446200))

    def test_all_pairs(self):
        pairs = csv_rows("pairs.csv")
        expected = {
            (a, b)
            for table in self.tables.values()
            for a, b in combinations(sorted(table), 2)
        }
        summary = Counter()

        def mapped(k):
            return self.forecast["screen"][k]["ideal"]["period_fs"]

        for r in pairs:
            a, b = r["a"], r["b"]
            expected.remove((a, b))
            diff = mapped(a) - mapped(b)
            routed = max(self.times[a][:2]) - max(self.times[b][:2])
            tag = (
                "tie"
                if diff * routed == 0
                else ("reversal" if diff * routed < 0 else "preserved")
            )
            self.assertEqual(
                (int(r["mapped_fs"]), int(r["typical_slower_side_fs"]), r["result"]),
                (diff, routed, tag),
            )
            summary[r["sample"], tag] += 1
            if tag == "reversal":
                self.assertLessEqual(min(abs(routed), abs(diff)), 50000)
        self.assertFalse(expected)
        self.assertEqual(
            (
                len(pairs),
                summary["reference", "reversal"],
                summary["stress", "reversal"],
            ),
            (664, 15, 20),
        )

    def test_sharp_lower_and_upper_certificates(self):
        results = raw("certificates")
        changed = {t for t, r in self.tasks.items() if r["mapped"] != r["fitted"]}
        self.assertEqual(changed, results.keys())
        totals = Counter()
        for t in changed:
            table = self.tables[t]
            a, b = self.tasks[t]["mapped"], self.tasks[t]["fitted"]
            for unit, model in product(("source", "mapped"), GROUPS):
                result = results[t][unit + "-" + model]
                keys = {
                    (j, c): (
                        j if unit == "source" else self.forecast["screen"][j]["map"],
                        part,
                    )
                    for j in table
                    for c, part in enumerate(GROUPS[model])
                }
                order = sorted(set(keys.values()))
                for side, l, r, mult in (("low", b, a, -1), ("high", a, b, 1)):
                    endpoint = constraint_rows(table, keys, l, r)
                    if side == "low":
                        critical = result["erase_quarter_fs"]
                        if critical is not None:
                            self.assertEqual(endpoint(critical), 0)
                            self.assertLess(endpoint(critical - 1), 0)
                        else:
                            self.assertLess(
                                endpoint(4 * max(max(z) for z in table.values())), 0
                            )
                    for ps in (0, 2, 5, 10, 25, 50):
                        q = ps * 4000
                        witness = result["radii"][str(ps)][side]
                        target = witness["value_quarter_fs"]
                        self.assertEqual(target, mult * endpoint(q))
                        signs = dict(zip(order, witness["signs"], strict=True))
                        self.assertTrue(set(signs.values()) <= {1, -1})
                        perturbed = {
                            j: [
                                4 * x + q * signs[keys[j, c]] for c, x in enumerate(row)
                            ]
                            for j, row in table.items()
                        }
                        self.assertEqual(
                            target, loss(perturbed, a) - loss(perturbed, b)
                        )
                        c = witness["setting"]
                        self.assertEqual(
                            loss(perturbed, l),
                            perturbed[l][c] - perturbed[witness["competitor"]][c],
                        )
                        totals[unit, model, ps, side] += target
        for row in csv_rows("intervals.csv"):
            for side in ("low", "high"):
                self.assertEqual(
                    int(row[f"sum_{side}_quarter_fs"]),
                    totals.pop(
                        (row["unit"], row["settings"], int(row["radius_ps"]), side)
                    ),
                )
        self.assertFalse(totals)

    def test_unselected_failure_excludes_entire_task(self):
        task = next(iter(self.tables))
        picks = {v["chosen"] for v in self.forecast["tasks"][task]["votes"].values()}
        job = min(self.tables[task].keys() - picks)
        jobs = dict(self.placements)
        jobs[job] = {"issues": ["tool failure"]}
        tasks, periods, pairs, _ = score.cases(self.forecast, jobs)
        self.assertEqual(
            [r["task"] for r in tasks if r["status"] != "complete"], [task]
        )
        self.assertTrue(
            all(r["status"] == "excluded" for r in periods if r["task"] == task)
        )
        self.assertTrue(
            all(r["result"] == "task_excluded" for r in pairs if r["task"] == task)
        )
        self.assertIsNone(
            next(r["mapped_minus_fitted_fs"] for r in tasks if r["task"] == task)
        )

    def test_missing_orientation_and_false_clearance(self):
        doc = raw("a")
        for fault in ("right", "source", "limits"):
            changed = deepcopy(doc)
            record = next(iter(changed["results"].values()))
            if fault == "right":
                del record["sides"]["right"]
            if fault == "source":
                record["source"] = "0" * 64
            if fault == "limits":
                record["sides"]["left"]["views"]["ss"]["limit_violations"] = 1
            with self.assertRaises((ValueError, AssertionError, RuntimeError)):
                placement.validate(changed, "a", self.forecast)
