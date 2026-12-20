"""Independent negative controls for pairing extracted geometries."""

import copy
import json
import unittest
from fractions import Fraction

from manufacturing.panels import extract

from . import compare_fills as fits


class Comparisons(unittest.TestCase):
    def test_ties(self):
        d = fits.statistics(
            {
                "a": (-1, 0),
                "b": (0, 1),
                "c": (1, -1),
                "d": (-1, 1),
                "e": (0, 0),
                "f": (1, 1),
                "g": (-1, -1),
            }
        )
        self.assertEqual(d["opposite"], 2)
        self.assertEqual(d["ties_changed"], 2)
        self.assertEqual(d["first_by_strict"], [[1, 1, 1], [0, 1, 1], [1, 0, 1]])
        self.assertEqual(d["strict_minus_first"], {"lower": 1, "equal": 3, "higher": 3})
        self.assertEqual(set(d["examples"]), {"c", "d"})
        tiny = Fraction(1, 10**100)
        self.assertEqual(fits.statistics({"n": (-tiny, tiny)})["opposite"], 1)

    def test_different_control(self):
        first, second = [
            json.loads((extract.stage(m)[1] / "response.json").read_bytes())
            for m in ("carryjoint", "strict-carryjoint")
        ]
        fits.headers(first, second)
        for path in (
            ("extractor",),
            ("pdk",),
            ("records", "bare", "gds"),
            ("records", "bare", "values_sha256"),
            ("records", "bare", "text_sha256"),
        ):
            with self.subTest(path=path):
                data = copy.deepcopy(second)
                sub = data
                for k in path[:-1]:
                    sub = sub[k]
                sub[path[-1]] = "0" * 64
                with self.assertRaises(ValueError):
                    fits.headers(first, data)

    def test_wire_swap(self):
        columns = "data,arithmetic,bypass,bit31,taps,clocks\n"
        sample = {
            "signals.csv": (
                "signal,spice_node," + columns + "a,n0,1,1,0,0,0,0\n"
            ).encode(),
            "exact.csv": (
                "net,bare,difference," + columns + "a,1,0,1,1,0,0,0,0\n"
            ).encode(),
        }
        self.assertEqual(fits.match(sample, sample)["data"], {"a": (0, 0)})
        for f, prior, post in (
            ("signals.csv", b"n0", b"n1"),
            ("exact.csv", b"a,1,", b"a,2,"),
            ("exact.csv", b"a,", b"b,"),
            ("signals.csv", b"1,1,", b"0,1,"),
        ):
            with self.assertRaises(ValueError):
                fits.match(sample, {**sample, f: sample[f].replace(prior, post)})

    def test_changed_mapping(self):
        first = {
            key: {}
            for key in (
                "pnl",
                "mapping",
                "cells",
                "controls",
                "history",
                "transistors",
                "diodes",
                "membership",
            )
        }
        with self.assertRaisesRegex(ValueError, "mapping"):
            fits.graph(first, {**first, "mapping": {"n1": "n2"}})


if __name__ == "__main__":
    unittest.main()
