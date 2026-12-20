"""Reject a spurious lower bound even when the claimed candidate count is correct."""

import json
import unittest

from asic.carryspan import verify_mixed

from . import certify, counting


class Counting(unittest.TestCase):
    def test_smaller_exists(self):
        # Either of two common words suffices under a one-private budget.
        rows = [{0, 1}, {0, 1}]
        with self.assertRaises(ValueError):
            counting.prove_omissions(rows, 1, 1)
        with self.assertRaises(ValueError):
            certify.enumerate_subsets(rows, 1, 2, {"lane": 0, "candidates": 2})

    def test_exclusion(self):
        lanes = [{0, 1}, {2, 3}]
        proof = counting.prove_omissions(lanes, 1, 1)
        self.assertEqual(proof, {"lane": 0, "candidates": 2})
        certify.enumerate_subsets(lanes, 1, 2, proof)
        with self.assertRaises(ValueError):
            certify.enumerate_subsets(lanes, 1, 2, {**proof, "candidates": 1})
        with self.assertRaises(ValueError):
            certify.enumerate_subsets(lanes, 1, 3, proof)

    def test_protocol(self):
        root = certify.ROOT / "60"
        self.assertFalse((root / "trial-book.json").exists())
        stop = json.loads((root / "stopped.json").read_bytes())
        self.assertIsNone(stop["registered_schedule"])
        book = json.loads((root / certify.filename("60")).read_bytes())
        block = book["layouts"]["carryflipjoint60"]["analysis"]["rise"]
        self.assertEqual(
            block["frontier"][6]["enumeration"], {"lane": 5, "candidates": 177100}
        )
        with self.assertRaises(ValueError):
            verify_mixed.certify([set(s) for s in block["lanes"]], block, extended=True)
