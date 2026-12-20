"""Controls for the registered filters, physical receipts and post hoc comparison."""

import json
import unittest
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from . import assess, delivery, independent, proof, stage, timing, verify_logic
from .delivery import RECORDS


class Offset(unittest.TestCase):
    def test_independent_reader(self):
        audit = independent.result()
        results = list(audit["cases"].values())
        self.assertEqual(sum(len(row["tap_order_failures"]) for row in results), 13)
        self.assertEqual(sum(row["pairing_order_reversals"] for row in results), 8)
        self.assertEqual(
            sum(row["pairing_order_changed_values"] for row in results), 27
        )
        self.assertTrue(
            all(k == 112 for row in results for _, _, k, _ in row["tap_order_failures"])
        )
        self.assertEqual(
            [
                sum(v["four_threshold_pass"] for v in row["gaps"].values())
                for row in results
            ],
            [4, 5, 4],
        )

    def test_score(self):
        summary, table = assess.assess(assess.archive(False, False, False))
        self.assertEqual(table, (RECORDS / "endpoint_pairs.csv").read_bytes())
        self.assertEqual(
            summary, json.loads((RECORDS / "assessment.json").read_bytes())
        )
        self.assertEqual(
            summary["paired_layout_verdict"], {"H1": True, "H2": False, "H3": True}
        )
        self.assertEqual(len(table.splitlines()), 1153)
        self.assertEqual(
            [row["corners"]["tt"]["winners"] for row in summary["outcomes"].values()],
            [["direct"]] * 3,
        )
        data = json.loads((RECORDS / "failed.json").read_bytes())
        self.assertEqual(data["run"]["conclusion"], "failure")
        self.assertEqual(data["run"]["head_sha"], delivery.SOURCE)
        self.assertIn("DPL-0033", str(data["annotations"]))
        self.assertNotIn(data["mode"], summary["outcomes"])

    def test_mutants(self):
        body = (RECORDS / "endpoint_pairs.csv").read_bytes()
        lines = body.splitlines(keepends=True)
        change = bytearray(lines[1])
        change[0] = ord("x")
        for source in (
            b"".join(lines[:-1]),
            body + lines[-1],
            lines[0] + bytes(change) + b"".join(lines[2:]),
        ):
            with self.assertRaises(ValueError):
                independent.decode(source)
        original = assess.archive(False, False, False)
        for variant in ("missing", "fork", "reset", "tap"):
            items = deepcopy(original)
            sample = items["offset"]["tt"]
            if variant == "missing":
                del items["offsetwide"]
            elif variant == "fork":
                sample["filter"]["rise"][0]["end"] = 1
            elif variant == "reset":
                sample["bypass"]["rise"][0]["period_fs"] = 0
            else:
                sample["filter"]["fall"][65]["period_fs"] += 1
            with self.assertRaises(ValueError):
                assess.assess(items)
        with self.assertRaises(ValueError):
            timing.unpack(timing.pack(b"payload") + timing.pack(b"extra"))

    def test_strict_cutoff(self):
        field = ("raw_bit7_gain_fs", "corrected_bit7_gain_fs")
        for threshold, opposite, passes in (
            (50000, False, False),
            (50001, False, True),
            (50001, True, False),
        ):
            template = assess.contrast(dict.fromkeys(stage.METHODS, 0))
            cases = {
                c: {f: dict.fromkeys(template, threshold) for f in field}
                for c in assess.CORNERS
            }
            if opposite:
                cases["ss"][field[1]]["direct/binary"] *= -1
            self.assertEqual(assess.judge(cases)["direct/binary"]["passes"], passes)

    def test_pin_and_coverage(self):
        verify_logic.check()
        for mode, run in delivery.RUNS.items():
            original = json.loads((RECORDS / (mode + ".json")).read_bytes())
            identity = original["pin"]
            self.assertEqual(len(original["registers"]["ordered_cells"]), 125)
            self.assertEqual(len(set(original["registers"]["state"])), 124)
            self.assertEqual(len(original["prechecks"]), 10)
            self.assertEqual(identity["run"], run)
            for k, v in (
                ("mode", "offsetswap"),
                ("revision", "0" * 40),
                ("run", "50553556025"),
                ("kit_tree", identity["evidence"]),
            ):
                with self.assertRaises(ValueError):
                    delivery.verify_pin(mode, {**identity, k: v})
            for v in ("base", "filter", "bypass"):
                source = timing.program(original["registers"], v)
                self.assertNotIn("set_false_path", source)
                self.assertNotIn("set_disable_timing", source)
                self.assertEqual(source.count("_through"), 4 if v != "base" else 0)
            receipt = json.loads(
                (RECORDS / "logic" / (mode + "-logic.json")).read_bytes()
            )
            for name in ("bad_clock", "sv_io", "sv_sensors", "sv_lane4"):
                changed = deepcopy(receipt)
                del changed["routed"]["claims"][name]
                with self.assertRaises(ValueError):
                    verify_logic.inspect(mode, changed)

    def test_locked_sources(self):
        self.assertEqual(stage.digest(stage.freeze()), delivery.LOCK)
        for width, mode in product(("", "wide"), ("offset", "offsetswap")):
            assignment = stage.positions(mode + width)
            self.assertEqual(tuple(assignment), proof.ROLES[int(mode == "offsetswap")])
            self.assertEqual(stage.rtl(mode), stage.rtl(mode + width))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "copy"
            stage.stage("offsetwide", path)
            with self.assertRaises(FileExistsError):
                stage.stage("offsetwide", path)
            self.assertIn("125", (path / "src/config.json").read_text())


if __name__ == "__main__":
    unittest.main()
