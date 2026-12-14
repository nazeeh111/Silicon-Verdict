"""Distinguish geometry and metric changes from the declared metadata fields."""

import struct
import unittest
from unittest.mock import patch

from manufacturing.records import digest, formatted

from . import rebuild as r


def tiny(clock, data):
    timestamp = bytes([clock]) * 24
    return (
        struct.pack(">HH", 28, 0x0102)
        + timestamp
        + struct.pack(">HH", 28, 0x0502)
        + timestamp
        + struct.pack(">HHH", 6, 0x0D02, data)
        + bytes.fromhex("0004070000040400")
    )


class Reproduce(unittest.TestCase):
    def test_gds(self):
        a, b, c = ({"p.gds": tiny(*v)} for v in ((0, 7), (1, 7), (0, 8)))
        self.assertEqual(r.classify(a, a, True)["p.gds"]["match"], "exact")
        self.assertEqual(r.classify(a, b, True)["p.gds"]["match"], "metadata")
        self.assertEqual(r.classify(a, b)["p.gds"]["match"], "changed")
        self.assertEqual(r.classify(a, c, True)["p.gds"]["match"], "changed")
        self.assertIs(r.metal(a["p.gds"], c["p.gds"])["applied"], False)
        with self.assertRaises(ValueError):
            r.classify(a, {"p.gds": a["p.gds"][:-1]}, True)

    def test_electrical(self):
        x = b'*DATE "Jan 9"\n*D_NET input 0.008\n'
        y = x.replace(b"Jan", b"Oct")
        z = y.replace(b"0.008", b"0.009")
        a = {"a.spef": x, "b.spef": x, "a.def": b"pin", "z": b"0"}
        b = {"a.spef": y, "b.spef": z, "a.def": b"Pin", "x": b"0"}
        d = r.classify(a, b, True)
        self.assertEqual(
            {k: v["match"] for k, v in d.items()},
            {
                "a.spef": "metadata",
                "b.spef": "changed",
                "a.def": "changed",
                "z": "removed",
                "x": "added",
            },
        )
        with self.assertRaisesRegex(ValueError, "date format"):
            r.classify(a, {"a.spef": y + x}, True)

    def test_fixed_scope(self):
        name = "final/metrics.json"

        def table(t, wire):
            return {
                name: formatted({"global_route__fastroute__march_s": t, "wire": wire})
            }

        self.assertEqual(
            r.classify(table(0, 8), table(4, 8), True)[name]["match"], "metadata"
        )
        self.assertEqual(
            r.classify(table(0, 8), table(4, 7), True)[name]["match"], "changed"
        )

    def test_signed_material(self):
        # The inventory hash alone cannot establish the originating run.
        body = b"delivery"
        desc = {
            "conclusion": "success",
            "head_sha": r.REV,
            "run_attempt": 1,
            "path": r.sources.BUILD,
            "html_url": r.m.REPOSITORY + "/actions/runs/" + r.RUN,
            "files": {"tt_submission.zip": digest(body)},
            "artifacts": [{"selected": 1}],
        }

        def use(run, v=body):
            with patch.object(
                r,
                "tree",
                return_value={
                    "README.md": b"origin",
                    "manifest.json": formatted(desc),
                    "tt_submission.zip": v,
                },
            ):
                r.receipt("a" * 40, True, run, r.REV)

        use(r.RUN)
        with self.assertRaises(ValueError):
            use(r.sources.RUNS["2x2"])
        with self.assertRaises(ValueError):
            use(r.RUN, body + b"!")
        desc["run_attempt"] = 2
        with self.assertRaises(ValueError):
            use(r.RUN)

    def test_replay(self):
        doc, n, same = r.replay()
        self.assertEqual((n, same, doc["disagreements"]), (96, 80, []))
        self.assertIs(doc["in_memory_only"]["matches"], True)
        self.assertNotEqual(doc["first"]["run"], doc["repeat"]["run"])
        self.assertEqual(len(doc["project_checks"]), 14)
        for tag in ("first", "repeat"):
            self.assertIs(doc[tag]["geometry"]["submission_allowed"], False)
            self.assertEqual(doc[tag]["geometry"]["gate_checks"], 16717)
            self.assertEqual(len(doc[tag]["geometry"]["prechecks"]), 10)
