"""Independently reconstruct period and motion results with the original archives."""

import csv
import gzip
import json
import unittest
import zlib
from itertools import pairwise

from . import audit, placement, stage

BASE = stage.HERE / "records"


def read(name):
    return json.loads(zlib.decompress((BASE / name).read_bytes()))


class Checks(unittest.TestCase):
    def test_actual_setting(self):
        logs = placement.verify()
        for key, record in logs.items():
            self.assertEqual(record["initial"], "0.8000")
            self.assertEqual(record["minimum"], "0.8000")
            self.assertTrue(record["warning"])
            self.assertEqual(
                len(record["adjustments"]), 0 if key[1] == "carrybase" else 12
            )
        data = json.loads((BASE / "placement.json").read_bytes())[0]
        broken = {**data, "placement": {**data["placement"], "warning": False}}
        with self.assertRaises(ValueError):
            placement.check(broken, 76, data["mode"], data["job"], placement.original)

    def test_motion(self):
        x = [[1, 2, "N"], [6, 0, "FS"], [1, 1, "S"]]
        result = audit.motion(x, [[1, 2, "FS"], [9, 4, "FS"], [1, 1, "S"]])
        self.assertEqual(
            (result["changed"], result["orientation_changes"], result["total_l1_nm"]),
            (2, 1, 7),
        )
        with self.assertRaises(ValueError):
            audit.motion(x, x[:-1])

    def test_signed_periods(self):
        with (BASE / "contexts.csv").open(newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 6)
        old = stage.HERE.parent / "records"
        for row in rows:
            mode = row["mode"]
            prior = json.loads((old / (mode + ".json")).read_bytes())
            doc = read(mode + "-delivery.json.z")
            self.assertEqual(prior["placement"], doc["placement"])
            self.assertEqual(prior["net_sha256"], doc["net_sha256"])
            stem = mode + "-" + row["corner"] + ".rpt"
            payload = zlib.decompress((BASE / (stem + ".z")).read_bytes())
            self.assertEqual(
                payload,
                gzip.decompress(
                    (old / "timing/carrybase" / (stem + ".gz")).read_bytes()
                ),
            )
            frame = json.loads(payload)
            for kind in ("arithmetic", "bypass"):
                maxima = {k: 0 for k in prior["methods"]}
                for sign in ("fall", "rise"):
                    endpoints = frame[kind][sign]
                    t = [v["period_fs"] for v in endpoints if 106 <= v["end"] < 122]
                    self.assertEqual(len(t), 16)
                    self.assertTrue(all(u < v for u, v in pairwise(t)))
                    for index, m in enumerate(prior["methods"]):
                        costs = [
                            v["period_fs"] for v in endpoints if v["end"] // 32 == index
                        ]
                        self.assertEqual(len(costs), 32)
                        p = max(costs)
                        self.assertEqual(p, int(row[f"{sign}_{kind}_{m}_fs"]))
                        self.assertGreater(min(p - min(t), max(t) - p), 50000)
                        maxima[m] = max(maxima[m], p)
                if kind == "arithmetic":
                    gap = maxima["default"] - maxima["skip8"]
                    self.assertGreater(gap, 50000)
                    self.assertEqual(gap, int(row["direct_minus_skip8_fs"]))
                    self.assertEqual(int(row["gap_change_fs"]), 0)
