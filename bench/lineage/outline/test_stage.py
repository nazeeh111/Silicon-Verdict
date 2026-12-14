"""Freeze the price and task matrix. Reject shape labels inconsistent with area."""

import json
import unittest

from manufacturing.records import TOP, digest

from . import devices, sources, stage, templates


class Stage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frame = stage.locked()

    def test_only_tiles(self):
        ref, info = stage.templates()
        h = ref["checks"]
        for k, row in self.frame["designs"].items():
            diff = [name for name, v in row["checks"].items() if v != h[name]]
            self.assertEqual(diff, [] if k == "1x2" else ["info.yaml"])
            updated = stage.metadata(info, k)
            self.assertEqual(
                updated.replace(f'tiles: "{k}"'.encode(), b'tiles: "1x2"'), info
            )
            self.assertEqual(digest(updated), row["checks"]["info.yaml"])
            self.assertEqual(
                row["three_kit_estimate_eur"],
                {"1x2": 1105, "2x1": 1105, "3x1": 1185, "2x2": 1265, "4x1": 1265}[k],
            )
        with self.assertRaises(ValueError):
            stage.metadata(info, "4x2")

    def test_assigned_inputs(self):
        seen = 0
        for task, methods in self.frame["cases"].items():
            for row in methods.values():
                a, b, x, y = row["stimulus"]
                shift = 8 if task.startswith("fir57_") else 2
                self.assertEqual(row["lanes"][:2], [shift, shift + 5])
                self.assertEqual(a + b * 256, row["initial"])
                self.assertEqual((a + b * 256) ^ (x + y * 256), 1 << row["flipped"])
                seen += 1
        self.assertEqual(seen, 24)

    def test_area_units(self):
        for shape, (x, y) in stage.SIZES.items():
            key = "final/def/" + TOP + ".def"
            content = {
                key: f"UNITS DISTANCE MICRONS 1000 ;\nDIEAREA ( 0 0 ) ( {x} {y} ) ;".encode(),
                "final/metrics.json": json.dumps({"design__die__area": x * y / 1e6}),
            }
            sources.extent(content, shape)
            with self.assertRaises(ValueError):
                sources.extent(content, "2x1" if shape == "1x2" else "1x2")
            content[key] = content[key].replace(b"1000 ;", b"2000 ;")
            with self.assertRaises(ValueError):
                sources.extent(content, shape)

    def test_cannot_promote_a_manual_fill(self):
        body = json.loads(
            (stage.monitor.BASE / "monitor/later/devices/density.json").read_bytes()
        )
        row = devices.summarize("1x2", body)
        self.assertTrue(
            row["strict_m2_impossible"] and row["coverage"] and row["hierarchy_match"]
        )
        self.assertEqual(row["markers"], 0)
        self.assertFalse(
            row["strict_construction"] or row["physical"] or row["approved"]
        )
        body["diagnostic"]["layers"]["M2"]["policy"] = "strict"
        with self.assertRaisesRegex(ValueError, "counterexample"):
            devices.summarize("1x2", body)

    def test_two_independent_archives(self):
        from scripts.archive_run import OUTLINE_FILES, OUTLINE_TIMES, OUTLINES

        self.assertEqual(set(OUTLINES), templates.verify() - {"1x2"})
        for shape in OUTLINES:
            time = [f for f in OUTLINE_TIMES if shape in f]
            self.assertEqual(len(time), 30)
            self.assertEqual(len([f for f in OUTLINE_FILES if shape in f]), 7)

    def test_size_table_is_not_a_template_directory(self):
        rows = json.loads(templates.RECORD.read_bytes())
        self.assertEqual(set(stage.SIZES) - templates.verify(), {"2x1", "3x1", "4x1"})
        self.assertNotEqual(
            templates.tree_signature(rows["entries"][:-1]), templates.TREE
        )
        rows["entries"].append(["100644", "tt_block_2x1_pgvdd.def", "f" * 40])
        self.assertNotEqual(templates.tree_signature(rows["entries"]), templates.TREE)
