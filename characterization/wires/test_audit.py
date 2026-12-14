"""Negative controls for the independent reconstruction."""

import json
import unittest
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from . import audit as a
from .spef import transform
from .test_wires import TOY


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = json.loads((a.BASE / "area/selection.json").read_bytes())[
            "outcomes"
        ]["development"]["add_draw"]["selected"]
        cls.reports = json.loads((a.HERE / "summary.json").read_bytes())["area"]

    def test_wire_edits(self):
        f = (10, 9, 11)
        _, ledger = transform(TOY, f)
        a.check_wire(TOY, list(f), ledger)
        for bad, reason in (
            (TOY.replace(b"PF", b"FF"), "units"),
            (TOY.replace(b"0.3\n", b"0.4\n", 1), "net capacitance"),
            (TOY.replace(b"*4:1 *2:1", b"*4:1 *2:2"), "mutual pair"),
            (TOY.replace(b" 200\n", b" -200\n"), "invalid element"),
            (TOY.replace(b" 200\n", b" 201\n"), "wire reconstruction"),
        ):
            with self.subTest(reason), self.assertRaisesRegex(ValueError, reason):
                a.check_wire(bad, list(f), ledger)
        self.assertEqual(
            a.substitute("  4 *6 1.000e-03 \t\n", Decimal("0.9")), "  4 *6 0.9 \t\n"
        )

    def test_trial_binding(self):
        a.bind({"add_draw": self.source})
        for reason in ("new trial", "wrong pair", "command drift", "unavailable score"):
            item = deepcopy(self.source)
            if reason == "new trial":
                item["stimulus"][0] ^= 1
            elif reason == "wrong pair":
                item["paths"].reverse()
                item["queries"].reverse()
            elif reason == "command drift":
                side = item["paths"][0]["case"]
                side[next(iter(side))] ^= 1
            else:
                item["available"] = False
            with self.subTest(reason), self.assertRaisesRegex(ValueError, reason):
                a.bind({"add_draw": item})

    def test_margins(self):
        absent = {"available": False}
        self.assertEqual(a.compare(absent, None, {}, {}), {"status": "unavailable"})
        tags = self.source["queries"]
        for gap, ref, expected in (
            (50000, 52000, False),
            (50001, 50000, False),
            (50001, 50001, True),
            (-50001, 50001, False),
        ):
            ceiling = {k: 700000 for k in a.CORNERS}
            pairs = {
                t[c]: {"required_fs": ceiling[c] + ref + max(0, gap if i < 2 else -gap)}
                for c in a.CORNERS
                for i, t in enumerate(tags)
            }
            out = a.compare(self.source, tags, pairs, ceiling)
            self.assertEqual(out["pass"], expected)
            self.assertEqual(out["opposite_pass"], gap < 0)
            self.assertEqual(out["gap_fs"], gap)
            self.assertEqual(out["reference_fs"], ref)

    def test_raw_path(self):
        path = {"path": [["n", 0, "ui_in[0]", "u/A"], ["m", 1, "u/Y", "r/D"]]}
        row = {
            "type": "check",
            "path_type": "max",
            "startpoint": "ui_in[0]",
            "endpoint": "r/D",
            "slack": 1.45e-8,
            "source_path": [
                {"pin": n, "sv_transition": r}
                for n, r in [
                    ("ui_in[0]", "^"),
                    ("u/A", "r"),
                    ("u/Y", "v"),
                    ("r/D", "fall"),
                ]
            ],
        }

        def verify(data, required=1500000):
            raw = json.dumps({"checks": [data]})
            a.raw_path(
                path,
                {"report_sha256": a.sha(raw.encode()), "required_fs": required},
                raw,
            )

        verify(row)
        with self.assertRaisesRegex(ValueError, "directed path"):
            verify(row, 1500001)
        row["source_path"][1]["sv_transition"] = "v"
        with self.assertRaisesRegex(ValueError, "directed path"):
            verify(row)

    def test_missing(self):
        for section in ("paths", "controls", "decisions", "corners", "grid"):
            payload = deepcopy(self.reports)
            one = payload[a.BASELINE]
            if section == "grid":
                payload.pop("10-9-11")
            elif section == "corners":
                one["controls"]["ss"]["max_min_slack_fs"].clear()
            else:
                one[section].popitem()
            with self.subTest(section), self.assertRaises(ValueError):
                a.inspect("area", payload, {}, False, False)
        with (
            TemporaryDirectory() as root,
            self.assertRaisesRegex(ValueError, "local evidence"),
        ):
            a.check(reports=Path(root))
