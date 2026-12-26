"""Rederive both geometry changes and all signed timing differences from raw columns."""

import csv
import gzip
import json
import unittest
import zlib
from itertools import pairwise

from . import analysis, stage

BASE = stage.HERE / "records"
OLD = stage.HERE.parent / "records"


def read(name):
    return json.loads(zlib.decompress((BASE / name).read_bytes()))


class Outcomes(unittest.TestCase):
    def test_placement(self):
        analysis.requests()
        items = json.loads((BASE / "comparison.json").read_bytes())["placements"]
        for mode, detail in items.items():
            new = read(mode + "-delivery.json.z")
            old = json.loads((OLD / (mode + ".json")).read_bytes())
            self.assertNotEqual(
                new["placement"]["def_sha256"], old["placement"]["def_sha256"]
            )
            self.assertTrue(detail["distinct_placement"])
            for group in ("state", "calibration"):
                k = group + "_origins_nm"
                a = new["placement"][k]
                b = old["placement"][k]
                if isinstance(a, dict):
                    self.assertEqual(a.keys(), b.keys())
                pairs = [
                    (a[i], b[i])
                    for i in (sorted(a) if isinstance(a, dict) else range(len(a)))
                ]
                pts = [abs(x - u) + abs(y - v) for (x, y, _), (u, v, _) in pairs]
                record = detail[group]
                self.assertEqual(
                    (len(pairs), sum(pts), max(pts)),
                    (record["count"], record["total_l1_nm"], record["max_l1_nm"]),
                )
                self.assertEqual(sum(x != y for x, y in pairs), record["changed"])
                self.assertEqual(
                    sum(x[2] != y[2] for x, y in pairs), record["orientation_changes"]
                )
                self.assertEqual(sum(x != 0 for x in pts), record["moved"])

    def test_all_arms(self):
        with (BASE / "contexts.csv").open(newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 6)
        differences = {}
        for row in rows:
            mode, corner = row["mode"], row["corner"]
            methods = read(mode + "-delivery.json.z")["methods"]
            stem = f"{mode}-{corner}.rpt"
            new = read(stem + ".z")
            old = json.loads(
                gzip.decompress(
                    (OLD / "timing/carrybase" / (stem + ".gz")).read_bytes()
                )
            )
            for kind in ("arithmetic", "bypass"):
                worst = {}
                for sign in ("rise", "fall"):
                    cur, before = new[kind][sign], old[kind][sign]
                    ref = [entry["period_fs"] for entry in cur if entry["end"] >= 106]
                    self.assertEqual(len(ref), 16)
                    self.assertTrue(all(x < y for x, y in pairwise(ref)))
                    for i, m in enumerate(methods):
                        current, prior = [
                            max(q["period_fs"] for q in rec if q["end"] // 32 == i)
                            for rec in (cur, before)
                        ]
                        prefix = f"{sign}_{kind}_{m}"
                        self.assertEqual(
                            current - prior, int(row[prefix + "_change_fs"])
                        )
                        self.assertEqual(current, int(row[prefix + "_fs"]))
                        self.assertEqual(
                            min(current - ref[0], ref[-1] - current),
                            int(row[prefix + "_margin_fs"]),
                        )
                        if kind == "arithmetic":
                            self.assertGreater(int(row[prefix + "_margin_fs"]), 50000)
                        worst[m] = max(worst.get(m, 0), current)
                if kind == "arithmetic":
                    diff = worst["default"] - worst["skip8"]
                    self.assertEqual(diff, int(row["direct_minus_skip8_fs"]))
                    differences[mode, corner] = diff
        self.assertEqual(
            (len(differences), min(differences.values()), max(differences.values())),
            (6, 686484, 2090687),
        )
