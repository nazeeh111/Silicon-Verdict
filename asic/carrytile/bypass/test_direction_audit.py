"""Independent corruption and coverage checks on genuine directional path reports."""

import csv
import json
import unittest
import zlib
from decimal import Decimal

from . import direction_audit as a
from . import directional as d
from . import review


class Reports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mode = d.LAYOUTS[0]
        cls.doc = review.delivered(cls.mode)
        cls.data = a.load(cls.mode, "tt")[1][0]
        cls.key = "lane_0_rise_fall.json"

    def test_identity(self):
        raw = self.data[self.key]
        paths = a.parse(raw, self.doc, 0, 0, 1)
        self.assertEqual(set(paths), {(0, 0, b, 1) for b in range(32)})
        for case in [(1, 0, 1), (0, 1, 1), (0, 0, 0)]:
            with self.subTest(group=case), self.assertRaises(ValueError):
                a.parse(raw, self.doc, *case)

    def test_perturbations(self):
        clean = json.loads(self.data[self.key])["checks"][0]
        for what in ("clock", "stage", "slack", "gate", "transition", "duplicate"):
            r = json.loads(json.dumps(clean))
            path = r["source_path"]
            i = next(i for i, t in enumerate(path) if t["pin"] == "delay_112/X")
            group = [r]
            if what == "clock":
                r["target_clock_edge"] = "fall"
            elif what == "stage":
                path[i]["pin"] = "delay_113/X"
            elif what == "slack":
                r["slack"] *= 0.9
            elif what == "gate":
                next(t for t in path if t["pin"] == "arithmetic_gate/X")["pin"] = (
                    "bypass_gate/X"
                )
            elif what == "transition":
                path[i]["sv_transition"] = "v"
            else:
                group.append(r)
            with self.subTest(what=what), self.assertRaises(ValueError):
                a.parse(json.dumps({"checks": group}), self.doc, 0, 0, 1)
        valid = json.dumps({"checks": [clean]})
        self.assertEqual(len(a.parse(valid, self.doc, 0, 0, 1)), 1)
        self.assertEqual(a.parse('{"checks":[]}', self.doc, 0, 0, 1), {})

    def test_missing_direction_is_never_zero(self):
        old = {k: a.Score(*v, "path") for k, v in a.original()[self.mode, "tt"].items()}
        point = next(iter(old))
        self.assertEqual(a.verify(old, old), 128)
        other = (*point[:3], 1 - point[3])
        worse = old[point]._replace(period=old[point].period + 1)
        with self.assertRaisesRegex(ValueError, "larger opposing"):
            a.verify(old, {**old, other: worse})
        with self.assertRaisesRegex(ValueError, "unavailable"):
            a.verify(old, {k: v for k, v in old.items() if k != point})

    def test_every_slot_from_the_printed_times(self):
        raw = zlib.decompress((d.HOME / "slots.csv.z").read_bytes())
        self.assertEqual(
            a.digest(raw),
            "b3479999fc9d973020a91026cb5386c00d87e8a930ea12739484df5bb2ad2327",
        )
        rows = list(csv.DictReader(raw.decode("ascii").splitlines()))
        self.assertEqual(len(rows), 12288)
        values = {}
        for row in rows:
            key = (
                row["layout"],
                row["corner"],
                int(row["mask"]),
                int(row["carry"]),
                int(row["lane"]),
                int(row["bit"]),
                int(row["initial"]),
            )
            period = 125000000 - round(Decimal(row["slack_s"]) * 10**15)
            self.assertEqual(period, int(row["period_fs"]))
            self.assertNotIn(key, values)
            values[key] = period, row["path_transitions_sha256"]
        checks = 0
        for (m, t), base in a.original().items():
            for (c, l, b, e), prior in base.items():
                for mask in range(4):
                    for p in (e, 1 - e):
                        self.assertEqual(
                            values[m, t, 0, c, l, b, p], values[m, t, mask, c, l, b, p]
                        )
                    pair = [values[m, t, mask, c, l, b, p][0] for p in (e, 1 - e)]
                    self.assertEqual((pair[0], max(pair)), (prior[-1], prior[-1]))
                    checks += 2
        self.assertEqual(checks, len(rows))


if __name__ == "__main__":
    unittest.main()
