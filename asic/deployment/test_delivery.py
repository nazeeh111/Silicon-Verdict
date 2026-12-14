"""Replay the same archive schema on an existing public DSP build."""

import json
import unittest

from manufacturing import recurrence

from . import delivery as d
from . import forecast, panel


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        parts = recurrence.core_parts()
        cls.meta = parts["signoff/two-manifest.json"]
        cls.parts = recurrence.restore(parts)["two"]
        cls.blob = parts["original/tt_submission.zip"]
        cls.pin = json.loads(parts["signoff/two.json"])["run_receipt"]
        m = json.loads(cls.meta)
        (artifact,) = [a for a in m["artifacts"] if a["name"] == "tt_submission"]
        cls.kit = {
            "tt_submission.zip": cls.blob,
            "README.md": b"",
            "manifest.json": d.formatted(
                {
                    **m,
                    "artifacts": [dict(artifact, selected=1)],
                    "files": {"tt_submission.zip": d.digest(cls.blob)},
                }
            ),
        }
        cls.files = {**cls.parts, "manifest.json": cls.meta, "README.md": b""}
        cls.source = {
            k.removeprefix("source/"): v
            for k, v in parts.items()
            if k.startswith("source/")
        }

    def test_archive(self):
        meta, data, blob = d.provenance(self.pin, self.files.copy(), self.kit)
        d.match(self.source, data, blob)
        report, net, sdc, spef, sdfs = d.inspect(meta, data)
        self.assertEqual(len(report["prechecks"]), 10)
        self.assertEqual(report["netlist"], d.digest(net))
        self.assertEqual(set(sdfs), {"tt", "ff", "ss"})
        self.assertEqual(report["spef_sha256"], d.digest(spef))
        self.assertEqual(report["sdc_sha256"], d.digest(sdc))
        self.assertFalse(report["physical"])
        self.assertFalse(report["approved_for_submission"])

    def test_reject(self):
        with self.assertRaisesRegex(ValueError, "missing kit"):
            d.provenance(self.pin, self.files.copy(), {})
        with self.assertRaises(ValueError):
            d.provenance(
                self.pin, {**self.files, "final/metrics.json": b"{}"}, self.kit
            )
        with self.assertRaises(ValueError):
            d.provenance(
                self.pin,
                self.files.copy(),
                {**self.kit, "tt_submission.zip": self.blob[:-1]},
            )
        with self.assertRaisesRegex(ValueError, "source mismatch"):
            d.match({**self.source, "src/project.v": b"changed"}, self.parts, self.blob)

    def test_withheld_order(self):
        doc = {
            "arms": {
                name: {"task": name, "methods": ["a", "b"], "sha256": ["a", "b"]}
                for name in panel.ARMS
            }
        }
        table = {}
        for name, b in zip(panel.ARMS, (101, 100, None), strict=True):
            table[name] = {
                "a": {"rtl": "a", "target": 100, "left": 99, "right": 100},
                "b": {"rtl": "b", "target": b, "left": 99, "right": b},
            }
        values = forecast.predictions(doc, table)
        self.assertEqual(
            [row["predicted"] for row in values.values()], ["first", "tie", "withheld"]
        )
        self.assertIsNone(values["digits"]["first_minus_second_fs"])
        table["digits"]["a"]["rtl"] = "z"
        with self.assertRaisesRegex(ValueError, "substitution"):
            forecast.predictions(doc, table)


if __name__ == "__main__":
    unittest.main()
