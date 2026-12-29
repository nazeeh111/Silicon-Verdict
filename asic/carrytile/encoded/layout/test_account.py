"""Cross-check the new path readout against existing data and deliberate faults."""

import copy
import csv
import io
import json
import unittest
from collections import Counter, defaultdict
from fractions import Fraction as Q

from . import account as a


class Accounting(unittest.TestCase):
    def test_integer_census(self):
        raw = a.report.restore(a.HERE, "terms.csv.z")
        summary = json.loads((a.HERE / "accounting.json").read_bytes())
        self.assertEqual(summary["terms_sha256"], a.digest(raw))
        self.assertIs(summary["physical"], False)
        self.assertIs(summary["prospective"], False)
        self.assertEqual(summary["measurements"], 0)
        prior = {}
        for view, filename in ((0, "slots.csv.z"), (12, "inverted.csv.z")):
            for r in csv.DictReader(
                io.StringIO(a.report.restore(a.HERE, filename).decode())
            ):
                key = (
                    r["layout"],
                    r["corner"],
                    view,
                    *(int(r[k]) for k in ("carry", "lane", "bit", "initial")),
                )
                prior[key] = int(r["period_fs"])
        rows = {}
        common = defaultdict(set)
        for r in csv.DictReader(io.StringIO(raw.decode())):
            m, t, mask = r["mode"], r["corner"], int(r["complement"])
            key = (
                m,
                t,
                mask,
                *(int(r[k]) for k in ("carry", "lane", "bit", "initial")),
            )
            self.assertNotIn(key, rows)
            pieces = {
                k: int(v)
                for k, v in r.items()
                if k.endswith("_fs") and k != "period_fs"
            }
            self.assertEqual(int(r["period_fs"]), prior[key])
            self.assertEqual(sum(pieces.values()), prior[key])
            self.assertLessEqual(abs(pieces["residual_fs"]), 25)
            self.assertEqual(pieces["uncertainty_fs"], 250000)
            self.assertEqual(int(r["delay_count"]), int(pieces["delay_cell_fs"] != 0))
            common[m, t, key[3]].add(pieces["common_fs"])
            rows[key] = pieces
        self.assertEqual((len(prior), len(rows), len(common)), (9216, 9216, 36))
        self.assertTrue(all(len(t) == 1 for t in common.values()))

        def gap_without_hold(k, c, m, t):
            # Form the two logical sums directly. Select the changing bit
            # using the remaining printed components and larger index.
            x = (1 << k) - 1
            pre = (x + c) & 0xFFFFFFFF
            post = (x + (1 - c)) & 0xFFFFFFFF
            pair = []
            for lane in (0, 1):
                left = []
                for j in range(32):
                    if ((pre ^ post) >> j) & 1:
                        key = (m, t, 0, c, lane, j, (pre >> j) & 1)
                        left.append((prior[key] - rows[key]["delay_cell_fs"], j))
                pair.append(max(left)[0])
            return (
                pair[0] - pair[1] if m.startswith("carrytile-") else pair[1] - pair[0]
            )

        counted = Counter()
        sums = defaultdict(Counter)
        for r in csv.DictReader(io.StringIO((a.HERE / "classes.csv").read_text())):
            m, t = r["layout"], r["corner"]
            c, k, n = int(r["carry"]), int(r["k"]), int(r["cases"])
            label = m + "/" + t
            counted[label] += n
            for lane in (0, 1):
                j = int(r["bit" + str(lane)])
                key = (m, t, 0, c, lane, j, c ^ int(j < k))
                factor = 1 if (lane == 0) == m.startswith("carrytile-") else -1
                for term, value in rows[key].items():
                    sums[label][term] += factor * n * value
            sums[label]["reselected"] += n * gap_without_hold(k, c, m, t)
        self.assertEqual(len(sums), 18)
        for label, terms in sums.items():
            report = summary["layouts"][label]
            self.assertEqual(counted[label], 2**65)
            new = terms.pop("reselected")
            self.assertEqual(Q(new, 2**65), Q(report["reselected_gap_fs"]))
            self.assertEqual(
                Q(sum(terms.values()) - terms["delay_cell_fs"], 2**65),
                Q(report["fixed_endpoint_gap_fs"]),
            )
            self.assertEqual(
                {k.removesuffix("_fs"): str(Q(v, 2**65)) for k, v in terms.items()},
                report["parts_fs"],
            )

    def test_route_and_time_controls(self):
        mode = "carrytile-f8"
        _, files = a.process.project(mode)
        doc = json.loads((a.delivery.BASE / mode / "delivery.json").read_bytes())
        graph, _ = a.assignments(mode, doc, files)
        with self.assertRaisesRegex(ValueError, "assignment order"):
            a.assignments(mode, {**doc, "methods": doc["methods"][::-1]}, files)
        with self.assertRaisesRegex(ValueError, "ancestry"):
            a.ancestry(graph, 0, 8, 1)
        with a.analyze.restore() as root:
            views = a.capture.read(mode, "tt", doc, root)
        row = json.loads(views["arithmetic", 0]["lane_0_rise_rise.json"])["checks"][0]
        dest = row["endpoint"][:-2]
        j = doc["registers"]["state"].index(dest)
        slot = a.slots("slots.csv.z")[mode, "tt", 0, 0, j, 0]

        def check(case):
            return a.partition(case, graph, slot, doc["registers"]["source"], dest)

        self.assertEqual(check(row)[0], int(slot["period_fs"]))
        for field in ("slack", "margin", "crpr"):
            with self.assertRaises(ValueError):
                check({**row, field: 0})
        for field in ("net", "cell", "pin"):
            changed = copy.deepcopy(row)
            changed["source_path"][-2][field] = "substitution"
            with self.assertRaises(ValueError):
                check(changed)
