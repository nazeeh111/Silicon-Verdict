"""Scale suffixes, duplicate handling and a negative control for spellings."""

import unittest
from collections import Counter
from decimal import Decimal

from manufacturing.records import digest, formatted

from . import extract as x


class Capacitors(unittest.TestCase):
    def test_suffix(self):
        tokens = ["5e-16", "0.0005p", "0.50f", "0.0000005N", "500a"]
        self.assertEqual(x.numeric(Counter(tokens)), Counter({Decimal(".5"): 5}))
        self.assertEqual(x.femto("-1.25f"), Decimal("-1.25"))
        self.assertEqual(x.femto("0"), 0)
        for unknown in ("NaN", "1fT", "1ff", "20k"):
            with self.assertRaisesRegex(ValueError, "unrecognized"):
                x.femto(unknown)

    def test_spelling(self):
        terms = {
            "bare": (Counter({"a b 1f": 2, "c d 0": 1}), Counter(["1f", "1f", "0"])),
            "filler": (
                Counter({"a b 1000a": 1, "a b 1f": 1, "c d 0": 1}),
                Counter(["1f", "1000a", "0"]),
            ),
        }
        self.assertEqual(x.quantify(terms)["filler"]["common"], 3)
        self.assertTrue(x.quantify(terms)["filler"]["equal"])
        terms["filler"][1]["-1f"] += 1
        self.assertEqual(x.quantify(terms)["filler"]["added"], 1)
        self.assertEqual(Decimal(x.quantify(terms)["filler"]["sum_fF"]), 1)
        self.assertFalse(x.quantify(terms)["filler"]["equal"])

    def test_network(self):
        terms = ["N1 N2 1f", "N1 VSS 0 ; **FLOATING"]
        caps = ["0", "1f"]

        def read(names):
            body = "".join(
                k + " " + t + "\n" for k, t in zip(names, terms, strict=True)
            )
            r = {
                "text_sha256": digest(body.encode()),
                "spice_cap_sha256": digest(formatted(terms)),
                "elements": {"C": 2},
                "capacitors": 2,
                "signs": {"positive": 1, "zero": 1},
                "sample_values": caps * 2,
                "values_sha256": digest(formatted(caps)),
            }
            return x.read_text(formatted(x.dsp_pex.pack(body)), r)

        self.assertEqual(read(["C1", "C2"]), (Counter(terms), Counter(caps)))
        for ids in (["C1", "C1"], ["C1", "Cb"]):
            with self.assertRaisesRegex(ValueError, "duplicated"):
                read(ids)
