"""Block changed inputs before any physical design command."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import evidence, frame, route


class BeforePlace(unittest.TestCase):
    def test_wrong_forecast(self):
        with (
            patch.object(route, "PRED", "a" * 64),
            self.assertRaisesRegex(ValueError, "freeze"),
        ):
            route.inputs()

    def test_missing_source_disallows_route(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "net.v").write_bytes(b"changed")
            invalid = {"source": "0" * 64, "map": "f" * 64}
            with (
                patch.object(route.lab, "implement"),
                patch.object(route.asic, "tool") as called,
            ):
                with self.assertRaisesRegex(ValueError, "remap"):
                    route.collect(root, 0, 3, "old", invalid, Path("not-used.tcl"))
                called.assert_not_called()

    def test_batch_identity(self):
        for phase in frame.PLACE:
            name = route.identity(phase, evidence.prior_tools(phase))
            self.assertEqual(name["freeze"], route.FORECAST)
            self.assertEqual(name["prior_revision"], route.REGISTERED)
            self.assertEqual(len(frame.group(phase)), 40)
            self.assertEqual(len(name["clock"]), 64)
        with self.assertRaises(ValueError):
            route.identity("map-b", {})

    def test_all_choices_unchanged(self):
        screen, tasks = route.inputs()
        self.assertEqual(len(screen), 160)
        self.assertEqual(len(tasks), 16)
        self.assertEqual(
            sum(t["votes"]["agreement"]["same_map"] for t in tasks.values()), 15
        )
        for t in tasks.values():
            self.assertEqual(
                t["votes"]["agreement"]["chosen"], t["votes"]["mapped"]["chosen"]
            )


if __name__ == "__main__":
    unittest.main()
