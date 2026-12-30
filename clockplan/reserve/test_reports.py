"""Exercise report import, the actual portable app and loss-preserving rosters."""

import csv
import io
import json
import random
import subprocess
import sys
import tempfile
import unittest
from itertools import combinations, product
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from .. import records, sheets
from . import reserve as r
from . import study


class Reports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ZipFile(study.APP) as z:
            cls.source = z.read("clockplan/starter.csv")
        cls.files = sheets.files(cls.source, records.Protocol(records.Grid()), 2)
        cls.table = study.check_saved()

    def test_boundaries(self):
        def at(width, plan):
            return self.table["adder", str(width), "4", plan]

        self.assertEqual(
            [at(w, "fixed")[8] for w in (0, 2999, 3000, 50000, 73999, 74000)],
            ["1/128", "1/128", "1/256", "1/256", "1/256", "1/512"],
        )
        self.assertEqual(
            at(50000, "survivors")[7:12], ["32769/8388608", "0", "7", "0", "16"]
        )
        self.assertEqual(at(50000, "fixed")[7:12], ["1/256", "1/256", "4", "4", "16"])
        self.assertEqual(self.table["retained", "50000", "4", "fixed"][8], "1/65536")
        self.assertEqual(
            self.table["sampled", "50000", "4", "fixed"][8], "1/4294967296"
        )
        self.assertEqual(self.table["binary", "50000", "5", "survivors"][7], "0")
        self.assertEqual(self.table["signed", "50000", "6", "fixed"][8], "24/409")

    def test_noninteractive_records(self):
        # Signed is in the CSV only. Check the all-row path, including a
        # different request with identical coverage but a different digest.
        with ZipFile(study.APP) as z:
            data = study.problem("signed", z.read("clockplan/signed.csv"))
        key = ("signed", "50000", "6", "fixed")
        for col, change in (
            (4, self.table[key][4].replace("2598", "2599")),
            (7, "0"),
            (9, "47"),
            (11, "999"),
            (12, "4"),
            (14, "0" * 64),
        ):
            row = self.table[key].copy()
            self.assertNotEqual(row[col], change)
            row[col] = change
            with (
                self.subTest(column=col),
                self.assertRaisesRegex(ValueError, "table mismatch"),
            ):
                study.check_rows("signed", self.table | {key: row}, data, 6, 50000)

    def test_corrupt_data(self):
        for member in r.INVENTORY - {"plan.json"}:
            with self.subTest(member=member), self.assertRaises(ValueError):
                r.panel(self.files | {member: self.files[member] + b"x"})
        doc = json.loads(self.files["plan.json"])
        for key, v in [
            ("physical", True),
            ("approved", 0),
            ("measurements", False),
            ("decision", "GO"),
            ("total_weight", 3),
            ("blocked_cases", 17),
            ("requests_fs", [7000]),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                r.panel(self.files | {"plan.json": r.packed(doc | {key: v})})
        for payload in (
            self.files["cases.csv"].replace(b"budget,A,A,", b"budget,B,A,", 1),
            self.files["cases.csv"].replace(b"stride,", b"stridex,", 1),
            self.files["cases.csv"].replace(b",blocked,", b",budget,", 1),
            self.files["cases.csv"].replace(b",covered,", b",budget,", 1),
            self.files["cases.csv"].replace(b"stride,", b"", 1),
        ):
            self.assertNotEqual(payload, self.files["cases.csv"])
            newer = doc | {"files": doc["files"] | {"cases.csv": r.sha(payload)}}
            with self.assertRaises(ValueError):
                r.panel(
                    self.files | {"cases.csv": payload, "plan.json": r.packed(newer)}
                )
        with self.assertRaisesRegex(ValueError, "repeated field"):
            r.panel(self.files | {"plan.json": b'{"schema":1,"schema":2}'})

    def test_replay_must_agree(self):
        data = r.panel(self.files)
        for cap in (0, 2, 4):
            with self.subTest(cap=cap):
                doc = r.analyse(data, cap, 50000)
                self.assertEqual(doc["source"]["total_weight"], "4")
                self.assertFalse(doc["physical"])
                self.assertEqual(doc["decision"], "HOLD")
        bounds, steps = r.reverse_bounds(data.jobs, data.menu, 2, 50000)
        bounds[2]["ordinary"] = (0, 0, 0, 0)
        with (
            patch.object(r, "reverse_bounds", return_value=(bounds, steps)),
            self.assertRaisesRegex(ValueError, "disagrees"),
        ):
            r.analyse(data, 2, 50000)

    def test_original_budget_current_lock_and_release(self):
        custom = records.Protocol(
            records.Grid.explicit([839000, 845000, 900000, 940000, 974000]),
            keep=(940000,),
        )
        data = r.panel(sheets.files(self.source, custom, 2))
        locked = r.analyse(data, 4, 0)
        self.assertTrue(
            all("940000" in t["requests_fs"] for t in locked["schedules"].values())
        )
        free = r.analyse(data, 4, 0, True)
        self.assertEqual(free["choices"]["0"]["fixed"], "s1")
        self.assertEqual(free["source"], locked["source"])
        with self.assertRaisesRegex(ValueError, "retained"):
            r.analyse(data, 0, 0)

    def test_cli_and_replay(self):
        with tempfile.TemporaryDirectory() as root:
            d = Path(root)

            def run(tool, *args, valid=True):
                result = subprocess.run(
                    [sys.executable, "-IB", str(tool), *args],
                    cwd=d,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=200,
                )
                self.assertEqual(result.returncode, 0 if valid else 2, result.stderr)
                return result.stdout

            run(
                study.APP,
                "--demo",
                "adder",
                "--rate-gsps",
                "16",
                "--reader-ps",
                "2",
                "--budget",
                "2",
                "--out",
                "plan",
            )
            run(study.APP, "--demo", "adder", "--verify", "plan")
            tool = study.HERE / "reserve.py"
            answer = run(
                tool, "plan", "--budget", "4", "--band-ps", "50", "--out", "out.json"
            )
            self.assertIn("1/4294967296", answer)
            raw = (d / "out.json").read_bytes()
            self.assertEqual(
                raw, r.packed(json.loads(study.DEMO.read_bytes())["sampled-50000"])
            )
            run(
                tool,
                "plan",
                "--verify",
                "out.json",
                "--policy",
                "fixed",
                "--roster",
                "requests.csv",
            )
            rows = list(csv.DictReader(io.StringIO((d / "requests.csv").read_text())))
            self.assertEqual(len(rows), 4)
            self.assertTrue(
                all(
                    x["decision"] == "HOLD" and x["result_sha256"] == r.sha(raw)
                    for x in rows
                )
            )
            for args in (
                ("--out", "out.json", "--budget", "4"),
                ("--verify", "out.json", "--budget", "4"),
                ("--budget", "4", "--roster", "x"),
                ("--budget", "4", "--policy", "fixed", "--roster", "plan/x"),
                (
                    "--budget",
                    "4",
                    "--roster",
                    "save",
                    "--policy",
                    "fixed",
                    "--out",
                    "save",
                ),
                ("--budget", "4", "--limit", "2", "--out", "incomplete"),
                ("--budget", "4", "--policy", "fixed", "--roster", "requests.csv"),
            ):
                run(tool, "plan", *args, valid=False)
            self.assertFalse((d / "incomplete").exists())
            self.assertEqual(raw, (d / "out.json").read_bytes())
            (d / "wrong").write_bytes(
                raw.replace(b'"physical":false', b'"physical":true')
            )
            run(tool, "plan", "--verify", "wrong", valid=False)
            (d / "plan/unexpected").write_bytes(b"x")
            run(tool, "plan", "--verify", "out.json", valid=False)

    def test_compaction_matches_minimum_on_real_band_starts(self):
        # All changes occur at integer endpoints. Double the scale to include
        # the open intervals between adjacent integers as well as exact ties.
        rng = random.Random(192715)
        for j in range(180):
            full = {
                str(t): sorted(rng.sample(range(1, 10), rng.randint(1, 4)))
                for t in range(rng.randint(1, 3))
            }
            w = rng.randrange(11)

            def responses(seq, w=w):
                return [
                    all(any(not (s <= 2 * x <= s + 2 * w) for x in xs) for xs in seq)
                    for s in range(-2 * w, 21)
                ]

            compact = r.thin(full, w)
            target = responses(full.values())
            self.assertEqual(target, responses(compact.values()))
            choices = [
                [c for k in range(1, len(xs) + 1) for c in combinations(xs, k)]
                for xs in full.values()
            ]
            actual = sum(map(len, compact.values()))
            for option in product(*choices):
                if sum(map(len, option)) < actual:
                    self.assertNotEqual(responses(option), target, j)

    def test_compact_case_failure_union(self):
        self.assertEqual(r.thin({"a": [1, 3, 8], "b": [3]}, 1), {"a": (3,), "b": (3,)})
        self.assertEqual(r.thin({"a": [1, 4, 8]}, 3), {"a": (1, 8)})
        docs = json.loads(study.DEMO.read_bytes())
        for p in ("fixed", "survivors"):
            self.assertEqual(len(r.roster(docs["adder-50000"], p).splitlines()), 17)


if __name__ == "__main__":
    unittest.main()
