"""Verify that only the six prespecified manual diagnostics are paired with strict copies."""

import json
import unittest

from manufacturing.records import digest

from . import bounds, extract, scans


class PairSelection(unittest.TestCase):
    def test_all_roots(self):
        self.assertEqual(len(extract.TILE_STRICT), 6)
        self.assertEqual(len(extract.TILE_MANUAL), 6)
        self.assertFalse(set(extract.TILE_STRICT) & set(extract.STRICT))
        for m in bounds.TILES:
            ident, p, _ = extract.stage("strict-" + m)
            mode, q, reader = extract.stage("manual-" + m)
            self.assertEqual((ident, p), (m, scans.ROOT / m))
            self.assertEqual(mode, m)
            self.assertNotEqual(p, q)
            expected = bounds.BASE
            if m == "carryflipbase":
                expected = expected / "neighbors"
            elif m != "carrybase":
                expected = expected / "refined"
            self.assertEqual(q, expected / m)
            self.assertEqual(digest((q / "manifest.json").read_bytes()), reader.PINS[m])
            pair = [json.loads((path / "density.json").read_bytes()) for path in (p, q)]
            s, a = [item["copy"] for item in pair]
            self.assertEqual(s["original"], a["original"])
            self.assertNotEqual(s["diagnostic"], a["diagnostic"])
            self.assertEqual(s["rules"]["markers"], 1)
            self.assertEqual(a["rules"]["markers"], 0)
            for v in (s, a):
                self.assertTrue(v["diagnostic_only"])
                self.assertFalse(v["physical"] or v["approved"] or v["operational"])
                self.assertEqual(
                    v["lvs"]["outcomes"],
                    {"reference": True, "flipflop": False, "width": False},
                )
            for upper in ("M3", "M4", "TM1"):
                self.assertEqual(s["layers"][upper], a["layers"][upper])
            if m == "carryflipbase":
                self.assertEqual(a["layers"]["M2"]["edge_nm"], 210)
                self.assertEqual(
                    [t["reached"] for t in a["layers"]["M2"]["trials"]], [False, True]
                )
        for mode in ("manual-carryspan", "manual-carryjoint", "strict-carrybase-extra"):
            with self.assertRaises(ValueError):
                extract.stage(mode)
