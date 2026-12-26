"""Test actual post-placement hashes and adversarial selector transcripts."""

import unittest

from manufacturing.records import digest

from ... import panel
from .. import place, records
from . import prepare as p
from . import simulate as s


class Forced(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = records.read("receipts.json", records.LOG)["trials"]["routed"]
        cls.cases = s.assemblies()["cases"]

    def test_assignments(self):
        examples = p.selected()
        for name, status in self.cases.items():
            codes = p.CASES[name]
            self.assertEqual(
                status["sites"], examples[name]["three_routes"]["choice"]["sites"]
            )
            self.assertEqual(digest(panel.probes(codes)), status["files"]["probe.svh"])
            self.assertEqual(
                digest(p.controls(p.carrier.bench(), codes)),
                status["files"]["testbench.sv"],
            )
            self.assertEqual(status["templates"]["roles"], list(codes))
            self.assertEqual(status["templates"]["sites"], status["sites"])
            self.assertFalse(set(status["lost"]) & set(status["sites"]))
            for key, v in place.HOLD.items():
                self.assertIs(type(status[key]), type(v))
                self.assertEqual(status[key], v)

    def test_first_address(self):
        first = self.old["reference"]["logs"]["1"]
        buf = ("\n".join(first["lines"]) + "\n").encode()
        actual = buf.replace(b"420 observed=421", b"293 observed=294")
        chosen = p.CASES["only_new_lower_route"]
        s.accept(chosen, "reference", 1, 1, actual)
        for bad in (
            buf,
            actual.replace(b"294", b"295"),
            actual.splitlines()[0] + b"\n",
            actual + b"\n",
        ):
            with self.assertRaises(ValueError):
                s.accept(chosen, "reference", 1, 1, bad)
        with self.assertRaises(ValueError):
            s.accept(chosen, "reference", 1, 0, actual)

    def test_reference_and_preload(self):
        for name, codes in p.CASES.items():
            for key in ("reference", "relocated"):
                old = self.old[key]["logs"]["0"]["lines"]
                log = s.expected(codes, key)
                self.assertEqual(len(log), len(old) - 1)
                buf = ("\n".join([*log, old[-1]]) + "\n").encode()
                s.accept(codes, key, 0, 0, buf)
                with self.assertRaises(ValueError):
                    s.accept(
                        codes, key, 0, 0, b"\n".join(buf.splitlines()[:-1]) + b"\n"
                    )
                if key == "reference" or name == "only_new_lower_route":
                    with self.assertRaises(ValueError):
                        s.accept(codes, key, 0, 0, ("\n".join(old) + "\n").encode())

    def test_no_macro_collision(self):
        self.assertEqual(p.rename(b"trial420 trial420", 420, 293), b"trial293 trial293")
        for bad in (b"trial420 trial293", b"other"):
            with self.assertRaises(ValueError):
                p.rename(bad, 420, 293)
