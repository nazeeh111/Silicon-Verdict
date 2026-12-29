"""Exhaustive, interior and provenance controls on the pilot analysis."""

import copy
import itertools
import json
import tempfile
import unittest
from fractions import Fraction as Q
from math import comb
from pathlib import Path
from unittest.mock import patch

from ...model import dumps
from .. import exercise, roster
from . import check, compare, loss, sampling, trial


def brute(table):
    """Test all integer points, including interior values and coincident maxima."""
    points = [
        list(itertools.product(*(range(lo, hi + 1) for lo, hi in box)))
        for _, box in table
    ]
    values = set()
    for realization in itertools.product(*points):
        values.add(
            tuple(
                max(
                    row[p[arm]] - min(row)
                    for (arm, _), row in zip(table, realization, strict=True)
                )
                for p in loss.POLICIES
            )
        )
    return values


class Reporting(unittest.TestCase):
    def test_all_slow_corner_rows(self):
        """Round the exact mean once, to the nearest fs, including ties."""
        here = Path(__file__).resolve().parent
        table = json.loads((here / "results.json").read_bytes())["transfer"]
        rows = (here / "README.md").read_text(encoding="utf8").splitlines()

        def ps(value):
            whole, frac = divmod(round(Q(value)), 1000)
            return f"{whole:,}.{frac:03d}"

        labels = {
            "nominal": "Nominal minimum",
            "upper": "Minimum upper bound",
            "nominal_common": "Common method, nominal",
            "upper_common": "Common method, upper bound",
            "binary": "Binary / Binary",
            "static": "Signed / Binary",
            "skew": "Skew / Skew",
            "direct": "Direct / Direct",
        }
        self.assertEqual(set(labels), set(table["per_probe"]))
        for k, name in labels.items():
            p = table["per_probe"][k]
            q = table["per_distinct_table"][k]
            counts = " / ".join(map(str, p["against_nominal"]))
            target = (
                f"| {name} | {ps(p['mean_fs'])} | {ps(p['worst_fs'])} | "
                f"{counts} | {ps(q['mean_fs'])} |"
            )
            self.assertEqual([r for r in rows if r.startswith(f"| {name} |")], [target])


class Intervals(unittest.TestCase):
    def test_exact_witness_for_every_policy(self):
        for table in [
            (
                (0, ((3, 5), (5, 6), (1, 3), (2, 4))),
                (1, ((1, 1), (5, 6), (2, 4), (1, 3))),
            ),
            (
                (1, ((1, 2), (2, 2), (3, 3), (5, 6))),
                (0, ((1, 1), (4, 5), (7, 7), (6, 8))),
                (0, ((4, 4), (3, 3), (3, 6), (6, 7))),
            ),
            ((1, ((8, 8),) * 4),),
        ]:
            values = brute(table)
            bounds, matrix = loss.differences(table)
            for i, p in enumerate(loss.POLICIES):
                self.assertEqual(
                    bounds[i],
                    (min(row[i] for row in values), max(row[i] for row in values)),
                    p,
                )
                for j in range(16):
                    value, pivot = matrix[i][j]
                    self.assertEqual(value, max(row[i] - row[j] for row in values))
                    answer = loss.witness(table, i, j, pivot)
                    self.assertEqual(
                        value,
                        loss.score(table, answer, i) - loss.score(table, answer, j),
                    )
                    self.assertLessEqual(value, bounds[i][1] - bounds[j][0])

    def test_strict_in_one_shared_table(self):
        data, tags = compare.data()
        table = compare.contexts(data, dict(compare.groups(tags))["w00717-2"], 25000)
        intervals, entries = loss.differences(table)
        self.assertEqual(intervals[9][1] - intervals[8][0], 33509)
        self.assertEqual(entries[9][8], (-16491, 5))
        sample = loss.witness(table, 9, 8, 5)
        self.assertEqual(
            loss.score(table, sample, 9) - loss.score(table, sample, 8), -16491
        )

    def test_altered_pivot_and_misassigned_layout(self):
        data, tags = compare.data()
        table = compare.contexts(data, dict(compare.groups(tags))["w00717-2"], 25000)
        sequence = tuple(row for _, row in table)
        record = json.loads(dumps(compare.details(table)))
        check.table(sequence, record)
        for bad in (sequence[::-1], sequence[:-2]):
            with self.assertRaises(ValueError):
                check.table(bad, record)
        for col in (0, 1):
            broken = copy.deepcopy(record)
            broken["max_delta_fs_and_pivot"][9][8][col] += 1
            with self.assertRaisesRegex(ValueError, "changed"):
                check.table(sequence, broken)
        with self.assertRaises(ValueError):
            loss.witness(table, 9, 8, -1)

    def test_bad_intervals(self):
        for row in (
            (),
            ((2, ((1, 2),) * 4),),
            ((0, ((1, False),) * 4),),
            ((0, ((1, 2),) * 3),),
            ((1, ((3, 2),) * 4),),
            ((1, ((0, 1),) * 4),),
        ):
            with self.assertRaises(ValueError):
                loss.differences(row)

    def test_interior_tie_and_retained_uncertainty(self):
        singleton = ((0, ((10, 16), (13, 13), (18, 19), (24, 25))),)
        _, values = loss.differences(singleton)
        self.assertEqual((values[0][5][0], values[5][0][0]), (3, 3))
        at_tie = [(13, 13, 18, 25)]
        self.assertEqual(
            loss.score(singleton, at_tie, 0), loss.score(singleton, at_tie, 5)
        )
        with self.assertRaises(ValueError):
            loss.score(singleton, [(13, 13, 18, 26)], 5)

    def test_changed_source_and_codec(self):
        with tempfile.TemporaryDirectory() as tmp:
            clone = Path(tmp) / "probes.csv"
            clone.write_bytes(
                compare.ROWS.read_bytes().replace(b"static,ff", b"static,tt", 1)
            )
            with (
                patch.object(compare, "ROWS", clone),
                self.assertRaisesRegex(ValueError, "probe table"),
            ):
                compare.data()
        blob = (compare.HERE / "certificates.json.z").read_bytes()
        with self.assertRaisesRegex(ValueError, "certificate"):
            compare.expand(blob + b"trailing data")
        with self.assertRaisesRegex(ValueError, "certificate"):
            compare.expand(blob[:-1])

    def test_choice_does_not_consult_slow(self):
        data, _ = compare.data()
        tag = "w00717-2"
        original = compare.forecast(data, tag)
        copy1 = {k: v for k, v in data.items() if k[1] != "ss"}
        self.assertEqual(original, compare.forecast(copy1, tag))
        altered = ((3, 1, 2, 1), (9, 7, 8, 3))
        copy1[tag, "ss"] = altered
        self.assertEqual(original, compare.forecast(copy1, tag))
        self.assertNotEqual(
            compare.cost(tag, original, altered),
            compare.cost(tag, original, data[tag, "ss"]),
        )


class Sampling(unittest.TestCase):
    def test_minimum_and_prior(self):
        self.assertEqual(sampling.design(), check.enrollment())
        for m, p, k in itertools.product(sampling.PLANS, sampling.CONTENT, range(4)):
            n = sampling.minimum(k, p, m)
            for j in (n - 1, n):
                chance = sum(
                    comb(j, i) * Q(p, 100) ** (j - i) * (1 - Q(p, 100)) ** i
                    for i in range(k + 1)
                )
                self.assertEqual(m * chance <= Q(1, 20), j == n)
                self.assertEqual(sampling.qualifies(j, k, p, m), j == n)
        self.assertEqual(
            [sampling.minimum(0, 90, m) for m in sampling.PLANS], [29, 42, 55]
        )

    def test_unknown_not_removed(self):
        self.assertEqual(sampling.evaluate([0] * 3, 90, 1)["status"], "too_few_units")
        self.assertEqual(
            sampling.evaluate([0] * 28 + [None], 90, 1)["status"], "unbounded"
        )
        self.assertEqual(sampling.evaluate([0] * 45 + [None], 90, 1)["upper_fs"], 0)
        self.assertIsNone(sampling.evaluate([0] * 44 + [None, None], 90, 1)["upper_fs"])
        self.assertEqual(
            sampling.evaluate(list(reversed(range(46))), 90, 1)["upper_fs"], 44
        )
        for vals in ([], [False], [1.5], [-2]):
            with self.assertRaises(ValueError):
                sampling.evaluate(vals, 90, 1)
        for m in (True, 0, 2, 17):
            with self.assertRaises(ValueError):
                sampling.evaluate([0], 90, m)

    def test_worst_per_lot(self):
        values = [{"worst_excess_fs": [[0, i]] * 16} for i in range(30)]
        devices = trial.cluster({i: [i] for i in range(30)}, values)
        lot = trial.cluster({"same": list(range(30))}, values)
        self.assertEqual(devices["1"][0]["upper_fs"], 29)
        self.assertEqual(lot["1"][0]["units"], 1)
        self.assertEqual(lot["1"][0]["status"], "too_few_units")
        self.assertEqual(devices["16"][0]["status"], "too_few_units")


class Evidence(unittest.TestCase):
    def test_decisions_and_missing(self):
        box = [[1, 1], [1, 1], [1, 1], [50001, 50001]]
        r = {"byte": {"status": "bounded", "method_boxes_fs": [box, box]}}
        no = {"byte": {"status": "unpaired"}}
        self.assertEqual(trial.device([r], "byte")["decision"][15], "meets")
        self.assertEqual(trial.device([r, no], "byte")["decision"][15], "unknown")
        self.assertNotIn("joint_upper_fs", trial.device([r, no], "byte"))
        box[-1] = [50002, 50005]
        self.assertEqual(trial.device([r, no], "byte")["decision"][15], "fails")
        self.assertEqual(
            trial.device([no], "byte")["worst_excess_fs"], [[0, None]] * 16
        )
        with self.assertRaises(ValueError):
            trial.device([], "byte")

    def test_real_capture_path_on_artificial_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "three"
            result = trial.rehearse(root)
            self.assertEqual(result["decision"], "HOLD")
            self.assertEqual(
                result["run_status"], {"complete": 10, "absent": 1, "interrupted": 1}
            )
            group = result["cohort"]
            self.assertEqual(
                (group["devices"], group["conditions"], group["probes"], group["lots"]),
                (3, 2, 3, 1),
            )
            self.assertEqual(group["full_byte_counts"][15], {"fails": 3})
            self.assertEqual(group["full_byte_counts"][5], {"unknown": 3})
            self.assertFalse(any(x["complete"] for x in group["full_byte"]))
            self.assertFalse(result["analysis"]["eligible_for_training"])
            self.assertFalse(group["assumptions_verified"])
            self.assertEqual(group["population_claim"], "withheld")
            self.assertEqual(
                (root / "pilot.json").read_bytes(),
                (trial.HERE / "example-freeze.json").read_bytes(),
            )
            self.assertEqual(
                (dumps(result) + "\n").encode(),
                (trial.HERE / "example-score.json").read_bytes(),
            )
            pin = result["roster"]
            seal = result["trial"]
            with self.assertRaisesRegex(ValueError, "before any"):
                trial.freeze(root, pin)
            with self.assertRaises(ValueError):
                trial.reopen(root, pin, "0" * 64)
            with self.assertRaises(ValueError):
                trial.score(root, pin, seal, "0" * 64)
            with (
                patch.object(loss, "LIMIT", 50_001),
                self.assertRaisesRegex(ValueError, "changed population"),
            ):
                trial.reopen(root, pin, seal)
            frozen = root / "pilot.json"
            frozen.write_bytes(frozen.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "external digest"):
                trial.reopen(root, pin, seal)

    def test_roster_must_precede_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "early"
            exercise.prepare(root, ndevices=1, conditions=exercise.CONDITIONS[:1])
            pin = roster.freeze(root, 403)
            (root / "raw").mkdir()
            with self.assertRaisesRegex(ValueError, "before any"):
                trial.freeze(root, pin)
            self.assertFalse((root / "pilot.json").exists())

    def test_swaps_repeats_and_missing_cells(self):
        enrolled = {
            "devices": 1,
            "source": "offline_fixture",
            "selected": ["a", "b"],
            "conditions": {"cold": {}},
            "blocks": [
                {
                    "lab": "l",
                    "lot": "lot",
                    "die": "d",
                    "condition": "cold",
                    "runs": {"four": "l1", "exchange4": "l2"},
                }
            ],
        }
        base = {
            "source": "offline_fixture",
            "origin_verified": False,
            "devices": 1,
            "layouts": list(loss.LAYOUTS),
            "eligible_for_training": False,
            "physical_admission": False,
        }
        item = {
            "lab": "l",
            "lot": "lot",
            "device": "d",
            "condition": "cold",
            "runs": ["l1", "l2"],
            "byte": {"status": "unpaired"},
            "bit": {"status": "unpaired"},
        }
        a, b = ({**item, "key": k} for k in ("a", "b"))
        valid = trial.reduction(enrolled, {**base, "rows": [a, b]})
        self.assertEqual(valid["devices"], 1)
        for broken in (
            [a],
            [a, a],
            [a, {**b, "runs": ["l2", "l1"]}],
            [a, {**b, "device": "x"}],
        ):
            with self.assertRaises(ValueError):
                trial.reduction(enrolled, {**base, "rows": broken})


if __name__ == "__main__":
    unittest.main()
