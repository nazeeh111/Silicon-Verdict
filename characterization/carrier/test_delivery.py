"""Deliberate pulse, pairing and transfer faults on retained data."""

from copy import deepcopy
from unittest import TestCase

from scripts.archive_run import LIMIT, archive_limit

from . import audit, cascade


class ReplayChecks(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = audit.load()

    def test_inventory(self):
        result = audit.summary(self.s)
        self.assertEqual(result["rows"], 297261)
        self.assertEqual(result["outcomes"], {"pair": 44, "missing_or_extra": 16})
        self.assertEqual(result["max_movement_fs"], 139)
        self.assertEqual(result["eligible"], 8)
        self.assertEqual(result["guards"], 60)
        self.assertEqual(result["unstable"], [])
        self.assertEqual(len(self.s["sources"]), 16)
        self.assertEqual(
            sum(len(cascade.plan(v, self.s)) for v in ("ff", "tt", "ss")), 22
        )
        for key, c in self.s["contrasts"].items():
            self.assertEqual(c["status"]["ideal"], "pair")
            self.assertEqual(c["status"]["heavy"], c["status"]["light"])
            self.assertEqual(c["status"]["base"], c["status"]["light"])
            if not c["eligible"]:
                self.assertIn("legacy", key)
                with self.assertRaises(ValueError):
                    cascade.target(key, "base", self.s)

    def test_movement(self):
        key = "low-current-ff"
        rows = deepcopy(self.s["cases"])
        base, fine = [
            rows[f"route-{key}-{q}"]["stages"]["project"]["probe"]
            for q in ("base", "fine")
        ]
        for field in ("period_fs", "low_fs"):
            prior = fine[field]
            fine[field] = base[field] + 10000
            self.assertTrue(audit.compare(rows)[key]["eligible"])
            fine[field] += 1
            self.assertFalse(audit.compare(rows)[key]["eligible"])
            fine[field] = prior
        fine["highs_fs"][1] += 11000
        self.assertFalse(audit.compare(rows)[key]["eligible"])

    def test_wrong_wave(self):
        key = "low-current-tt"
        s = deepcopy(self.s)
        p, h, k = cascade.target(key, "base", s)
        s["sources"][k]["voltage_seconds"] = s["sources"][k[:-4] + "fine"][
            "voltage_seconds"
        ]
        with self.assertRaisesRegex(ValueError, "terminal replay"):
            cascade.line(0, "node", "tt", p, h, k, s)

    def test_all_points_transferred(self):
        for v in ("ff", "tt", "ss"):
            for key, q in cascade.plan(v, self.s):
                p, h, k = cascade.target(key, q, self.s)
                drive = cascade.line(0, "clk", v, p, h, k, self.s)
                if k:
                    self.assertEqual(
                        drive.count("p "), 13 + self.s["plots"][k]["points"]
                    )
                    self.assertLess(max(map(len, drive.splitlines())), 320)
                else:
                    self.assertEqual(drive.count("p "), 21)

    def test_disagree(self):
        a = {
            "qualified": True,
            "observed": {
                str(k): {"low": "good", "target": "wrong" if k in (10, 13) else "good"}
                for k in range(10, 14)
            },
        }
        self.assertEqual(cascade.assess(a, a), "skew")
        b = deepcopy(a)
        b["observed"]["12"]["low"] = "wrong"
        self.assertEqual(cascade.assess(b, b), "mixed")
        self.assertEqual(cascade.assess(a, b), "disagreement")
        a["qualified"] = False
        self.assertEqual(cascade.assess(a, a), "invalid")

    def test_trace_archive(self):
        suffix = "a" * 40
        self.assertEqual(archive_limit("audit-transient-capture-" + suffix), 2 * LIMIT)
        self.assertEqual(archive_limit("audit-transient-cascade-" + suffix), 2 * LIMIT)
        for label in (
            "tt_submission",
            "audit-ui-" + suffix,
            "audit-transient-capture-",
            "other-transient-capture-" + suffix,
            "audit-transient-capture-" + suffix + ".txt",
        ):
            self.assertEqual(archive_limit(label), LIMIT)
