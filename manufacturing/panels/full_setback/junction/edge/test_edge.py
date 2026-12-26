"""Guard the area accounting, exact contacts and the scope of the row bound."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import audit as a
from . import miniature as tiny

BOXES = [(420, 420, 1420, 1420)]
PARAMS = [0, 0, 1, 0]
STEP = b"step 0 0 1 0 1 0 0 1 1000000 1000000 1000000 1000000 0 0\n"
END = b"final 1 1000000\n420 420 1420 1420\n"
BACK = b"bracket 0 0 0 1 0 0 0 1000000 1000000 1000000 0\n"


def trial():
    log, _ = a.transcript(STEP + END, [PARAMS], BOXES, [])
    return log["steps"]


class Edge(unittest.TestCase):
    def test_matching(self):
        (bound,) = a.reverse_lines(BACK, trial(), BOXES)
        self.assertEqual(
            bound["minimum_deficit_nm2"], a.tile.TARGET - a.tile.AREA - 1000000
        )

    def test_reject_changed_schedule_or_score(self):
        for bad in (
            STEP.replace(b"0 0 1 0", b"0 0 1 1"),
            STEP.replace(b"1000000", b"1000025", 1),
            STEP.replace(b"1000000 0 0", b"1000025 0 0"),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                a.transcript(bad + END, [PARAMS], BOXES, [])
        with self.assertRaisesRegex(ValueError, "terminal geometry"):
            a.transcript(STEP + END.replace(b"1420", b"1425"), [PARAMS], BOXES, [])

    def test_forbid_unselected_and_colliding_ties(self):
        proposal = STEP[:-4] + b"1 1\n420 420 1420 1420\n"
        with self.assertRaisesRegex(ValueError, "extra span"):
            a.transcript(proposal + b"420 425 1420 1425\n" + END, [PARAMS], BOXES, [])
        moved = proposal + b"425 420 1425 1420\n" + END
        # Old clearance is 420 nm. The proposed tie leaves just 415 nm.
        with self.assertRaises(ValueError):
            a.transcript(moved, [PARAMS], BOXES, [(1840, 420, 2000, 1400)])
        _, unchanged = a.transcript(moved, [PARAMS], BOXES, [])
        self.assertEqual(unchanged, BOXES)

    def test_duplicate_missing_misplaced_or_excessive_allowance(self):
        for bad in (
            b"",
            BACK + BACK,
            BACK.replace(b"bracket", b"score"),
            BACK.replace(b"0 0 0 1", b"0 0 1 1"),
            BACK.replace(b"0 0 0 1", b"1 0 0 1"),
            BACK.replace(b"1000000", b"1000025", 1),
            BACK.replace(b"1000000 0\n", b"1000025 0\n"),
            BACK.replace(b"1000000 0\n", b"999975 0\n"),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                a.reverse_lines(bad, trial(), BOXES)

    def test_bin_budget(self):
        boxes = [*BOXES, (420, 1840, 1420, 2840)]
        test = {
            "parameters": [0, 1, 1, 4],
            "row": 1,
            "neighbors": 1,
            "options": 4,
            "initial_nm2": 2000000,
            "candidate_nm2": 2000000,
        }
        valid = b"bracket 0 1 4 1 1 1000 4 2000000 2000000 2015000 15000\n"
        self.assertEqual(
            a.reverse_lines(valid, [test], boxes)[0]["max_rounding_nm2"], 15000
        )
        for bad in (
            valid.replace(b" 15000\n", b" 15025\n"),
            valid.replace(b"1000 4", b"1005 4"),
            valid.replace(b" 4 200", b" 3 200"),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                a.reverse_lines(bad, [test], boxes)
        with self.assertRaisesRegex(ValueError, "rounding budget"):
            a.reverse_lines(
                valid.replace(b"0 1 4", b"0 1 1732"),
                [{**test, "parameters": [0, 1, 1, 1732]}],
                boxes,
            )

    def test_limit_round_trip_and_false_threshold(self):
        one = trial()[0]
        limit = a.reverse_lines(BACK, [one], BOXES)[0]
        a.check_limit(limit, one, BOXES)
        for key in limit:
            with self.subTest(key=key), self.assertRaises(ValueError):
                a.check_limit({**limit, key: limit[key] + 25}, one, BOXES)

    def test_original_vs_changed_neighbor_pool(self):

        evidence = a.published()
        raw = (a.ROOT / "original.json").read_bytes()

        trial = json.loads(raw)
        self.assertEqual(trial["step"]["neighbors"], 37)
        self.assertEqual(evidence["independent_trials"][0]["steps"][0]["neighbors"], 35)
        with TemporaryDirectory() as tmp, patch.object(a, "ROOT", Path(tmp)):
            (Path(tmp) / "original.json").write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "original control digest"):
                a.original_control([], [], evidence)

    def test_leftmost_cell_and_exact_corner(self):
        case = (14, [(7, 6, 9, 7)], [])
        self.assertEqual(tiny.distance((0, 0, 3, 3), case[1][0]), 25)
        self.assertEqual(tiny.enumerate_cases(case)[0], 9)
        self.assertFalse(tiny.free((0, 0, 3, 4), case[1]))
        with self.assertRaisesRegex(ValueError, "illegal contact"):
            tiny.candidate("21 1 0 0 3 7", case, 21)
        self.assertIn(case, list(tiny.test_set()))

    def test_both_engines_against_exhaustive_controls(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            report = a.tiny(
                a.program(home, "tiny.cpp", "forward"),
                a.program(home, "reverse.cpp", "reverse", True),
            )
        self.assertEqual(
            (report["cases"], report["base_pool"], report["menu_settings"]),
            (340, 77457, 1939),
        )
        self.assertEqual(report["positive_x_exact_diagonal"], 60)


if __name__ == "__main__":
    unittest.main()
