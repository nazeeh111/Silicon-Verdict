"""Sanity checks on public source and geometry selection."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from .inputs import DEFAULT, inputs
from .models import inventory, library


class ReferenceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = inputs(Path(os.environ.get("SV_SKY_CACHE", DEFAULT)))

    def test_cache(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                inputs(Path(tmp))

    def test_geometry(self):
        scope = {"and2_1", "or2_1"}
        with self.assertRaises(ValueError):
            inventory("X0 foo bar gnd pwr unknown w=640n l=120n")
        small = library(self.files, scope)
        full = library(self.files, scope, full=True)
        self.assertLess(small.count(".model "),full.count(".model "))
        for line in small.splitlines():
            if line.startswith(".model "):
                self.assertIn(line+"\n", full)
        for name in scope:
            self.assertIn(self.files[f"sky130_fd_sc_hd__{name}.spice"], small)
        self.assertFalse(any(row.lower().startswith(".include") for row in small.splitlines()))
