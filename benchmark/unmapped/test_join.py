"""In-memory assembly fault tests. Reuse old measurements only as labeled fixtures."""

import copy
import itertools
import json
import unittest
from unittest.mock import patch

import acquire as a
import assess
import judgment as j
import signals
import test_judgment as example
from judgment import r


def fixture():
    """Keep the new task dimensions and populate them with *old* mock costs."""
    frame = json.loads(a.issue.digits.SCHEDULE.read_bytes())
    keys = frame["sample"] + frame["stress"]
    roster = list(itertools.product(keys, j.METHODS))
    prior = {}
    ice = {}
    sides = {k: {} for k in ("left", "right")}
    choices = {}
    old = example.Layouts
    old.setUpClass()
    labels = [
        "direct",
        "binary",
        "signed",
        "skew",
        "shared",
        "joint",
        "shared",
        "signed",
        "skew",
    ]
    for i, t in enumerate(keys):
        cost = {k: {} for k in j.FORECAST}
        for m, q in zip(j.METHODS, labels, strict=True):
            index = i * 6 + r.project.METHODS.index(q)

            def rec(x, t=t, m=m):
                return {**copy.deepcopy(x), "task": t, "method": m}

            prior[t, m] = rec(old.nom[index])
            ice[t, m] = rec(old.fpga[index]["row"])
            for side, group in sides.items():
                group[t, m] = rec(old.sides[side][index])
            for col in j.FORECAST:
                cost[col][m] = (
                    prior[t, m]["ideal"]["period_fs"]
                    if col == "mapped_fs"
                    else ice[t, m][col]
                )
        choices[t] = {
            "pick": {c: a.smallest(values) for c, values in cost.items()},
            "cost": cost,
        }
    return frame, roster, ice, {"prepare": prior, **sides}, {"choices": choices}


class Join(unittest.TestCase):
    def test_propagate_failure(self):
        frame, roster, ice, rows, before = fixture()
        task = frame["sample"][7]
        key = (task, "digits")
        flags = [k != key for k in roster]
        files = {}
        for pair, ok in zip(roster, flags, strict=True):
            t, m = pair
            record = json.loads(signals.encode(t, m, {"name": t, "tag": m}))
            record["receipt"].update(stage="left", success=ok)
            if not ok:
                record["receipt"]["failure"] = "deliberate incomplete place and route"
            files[pair] = r.encoded(record)

        # Stub the expensive primitive and map parsers only. Retain the archive,
        # task, row order, failure and scoring paths from the production reader.
        def layout(blob, t, m, phase):
            self.assertEqual(blob, files[t, m])
            return copy.deepcopy(rows[phase][t, m])

        def read(t, m):
            return files[t, m]

        with (
            patch.object(a.engine, "read", layout),
            patch.object(
                a.net_check, "inspect", lambda _, phase, row: row["connectivity"]
            ),
            patch.object(
                r.project.reader,
                "prepare",
                lambda data, kind, t, m: copy.deepcopy(rows["prepare"][t, m]),
            ),
        ):
            output = a.collect("left", roster, flags, read, rows["prepare"])
            self.assertEqual(len(output), 288)
            self.assertEqual(sum("views" in x["left"] for x in output), 287)
            self.assertEqual(sum("missing" in x["left"] for x in output), 1)
            rows["left"] = dict(zip(roster, output, strict=True))
            forged = json.loads(files[key])
            forged["receipt"]["method"] = "signed"
            with self.assertRaisesRegex(ValueError, "failure record"):
                a.report(r.encoded(forged), *key, "left")
            with self.assertRaisesRegex(ValueError, "job status"):
                a.collect("left", [key], [True], read, rows["prepare"])
        checked, panels, results = assess.evaluate(frame, ice, rows, before)
        self.assertEqual(checked["unobserved"], [[*key, "left"]])
        self.assertEqual(panels[task]["digits"]["left_issues"], ["failed"])
        self.assertIsNone(panels[task]["digits"]["target"])
        sample = results["sample"]
        self.assertEqual(
            (sample["tasks"], sample["complete"], sample["incomplete"]),
            (24, 23, [task]),
        )
        self.assertEqual(results["stress"]["complete"], 8)
        primary = sample["learned_minus"]["analytic"]
        self.assertIsNone(primary["full_mean_pp"])
        self.assertEqual(len(primary["observed_delta_fs"]), 24)
        self.assertEqual(primary["complete_cases"]["n"], 23)
        self.assertEqual(
            sample["log_ratio_to_signed"]["learned"]["excluding_signed_aliases"][
                "observed"
            ],
            0,
        )
        self.assertEqual(
            len(assess.tables(panels, results)["outcomes.csv"].splitlines()), 289
        )

    def test_source_drift(self):
        frame, _, ice, rows, before = fixture()
        j.check_aliases(rows, ice)
        hit = (frame["sample"][0], "learned")
        rows["right"][hit]["right"]["views"]["ff"]["period_fs"] += 1
        with self.assertRaisesRegex(ValueError, "equal source drift in right"):
            assess.evaluate(frame, ice, rows, before)

    def test_task_lists(self):
        frame, roster, ice, rows, before = fixture()
        x = frame["sample"]
        for names in (x[:-1], list(reversed(x)), x + frame["stress"], x[:23] + [x[0]]):
            with self.assertRaisesRegex(ValueError, "cohort"):
                assess.evaluate({**frame, "sample": names}, ice, rows, before)
        ice.pop(roster[7])
        with self.assertRaisesRegex(ValueError, "omitted"):
            assess.evaluate(frame, ice, rows, before)


if __name__ == "__main__":
    unittest.main()
