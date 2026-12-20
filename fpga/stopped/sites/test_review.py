"""Recheck the solver evidence and the alternate edge target."""

import json
import unittest

from . import check, comparison, solver


class Review(unittest.TestCase):
    def test_forward_control(self):
        for mode in check.MODES:
            scores = comparison.compare(mode)
            self.assertEqual(scores["weaker"]["identified"], 40)
            self.assertEqual(scores["remove"]["identified"], 32)
            # Four transactions are obligatory. Fewer than 18 edges
            # cannot separate even the four unmodified data bits.
            for budget in (17, 18):
                self.assertLess(2 ** (budget - 16), 5)
            self.assertEqual(2 ** (18 - 16), 4)

    def test_sat_witness_is_specific(self):
        for mode in check.MODES:
            doc, logs = solver.verify(mode)
            for key, other in (("inverted", False), ("original", True)):
                with self.assertRaises(ValueError):
                    solver.evidence(logs[key], other)
            for mutated in (
                logs["inverted"].replace(
                    b"00000001" * 7 + b"00000000", b"00000001" * 8
                ),
                logs["inverted"].replace(b"SAT proof finished", b"UNFINISHED"),
                logs["inverted"] + logs["inverted"],
            ):
                with self.assertRaises(ValueError):
                    solver.evidence(mutated, True)
            raw = (solver.STORE / mode / "original.txt.gz").read_bytes()
            for bad in (b"", raw[:-5], raw + raw):
                with self.assertRaises(ValueError):
                    solver.decode(bad)
            job = {
                "id": solver.JOBS[mode],
                "head_sha": solver.REVISION,
                "name": f"proof ({mode})",
                "status": "completed",
                "conclusion": "success",
                "run_id": solver.RUN,
            }
            note = {
                "title": "Conditional storage proof",
                "message": json.dumps(doc),
                "annotation_level": "notice",
            }
            jobs = {"jobs": [job]}
            solver.match(mode, doc, jobs, [note])
            for notes in (
                [],
                [note, note],
                [{**note, "message": "{}"}],
                [{**note, "annotation_level": "warning"}],
            ):
                with self.assertRaises(ValueError):
                    solver.match(mode, doc, jobs, notes)
            for key, val in (
                ("id", 0),
                ("head_sha", "x"),
                ("status", "queued"),
                ("conclusion", "failure"),
            ):
                with self.assertRaises(ValueError):
                    solver.match(mode, doc, {"jobs": [{**job, key: val}]}, [note])


if __name__ == "__main__":
    unittest.main()
