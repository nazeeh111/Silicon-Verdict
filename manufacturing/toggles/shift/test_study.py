"""Boundary, election, gate receipt and area controls for the transfer."""

import itertools
import json
import tempfile
import unittest
from fractions import Fraction as Q
from pathlib import Path
from unittest.mock import patch

from .. import forms
from ..paired import run
from ..paired.test_bounds import graph
from . import activity, gateproof, physical, receipt, study
from . import geometry as g


class Transfer(unittest.TestCase):
    def test_words(self):
        ver = activity.step(range(65536), [w // 256 for w in range(65536)])
        literal = [study.switches(w) for w in range(65536)]
        self.assertEqual(literal, list(zip(*ver, strict=True)))
        self.assertEqual(study.switches(0), (53257, 0))
        self.assertEqual(study.switches(65535), (65025 ^ 53257, 174))
        self.assertEqual(study.switches(44474)[0], 44475)

    def test_signs(self):
        self.assertEqual(study.signed_order((1, 3), (4, 7), None), -1)
        self.assertEqual(study.signed_order((7, 8), (5, 5), None), 1)
        self.assertEqual(study.signed_order((3, 3), (3, 3), None), 0)
        near = (1, 2), (2, 3)
        self.assertEqual(study.signed_order(*near, lambda: (2, 2)), 0)
        self.assertEqual(study.signed_order(*near, lambda: (Q(3, 2), Q(5, 2))), -1)
        self.assertRaises(ValueError, study.signed_order, *near, lambda: (0, 2))
        self.assertEqual(
            study.parse_labels(
                {"cases": {k: {"printed_total": 5} for k in study.CANDIDATES}}
            ),
            (0, True),
        )

    def test_incompatible_graph(self):
        a, b = graph(3), graph(9)
        b["mutual"] = b["mutual"][:-1]
        data = {"cases": {"west": {"model": a}, "east": {"model": b}}}
        _, pair, stats, why = study.matrices(data)
        self.assertEqual((pair, stats, why), (None, None, "mismatched graphs"))
        row = [[(1, 2)] * 6, [(4, 5)] * 6]
        intervals = study.pair_bounds(row, pair)
        self.assertEqual(intervals.pop("original"), (-4, -2))
        self.assertTrue(all(z is None for z in intervals.values()))

    def test_functions_and_large_mask(self):
        z = graph(10)
        f = forms.derive(z)
        states = list(itertools.product((-1, 0, 1), repeat=3))

        def plane(i, d):
            return sum(1 << k for k, x in enumerate(states) if x[i] == d)

        stim = {
            f"t{i:04d}": (plane(i, -1), plane(i, 1)) if i < 3 else (0, 0)
            for i in range(2049)
        }
        p = {key: {ij: (q, q) for ij, q in row.items()} for key, row in f.items()}
        with tempfile.TemporaryDirectory() as root:
            meta, blob = study.compute(run.executable(Path(root)), stim, p)
        self.assertEqual(meta["units_per_fF"], 5 * 10**13)
        for i, x in enumerate(states):
            vals = run.ROW.unpack_from(blob, i * run.ROW.size)
            for j, key in enumerate(forms.NAMES):
                value = forms.evaluate(f[key], x) * study.SCALE
                self.assertLessEqual(vals[2 * j], value)
                self.assertGreaterEqual(vals[2 * j + 1], value)

    def test_pins(self):
        doc = gateproof.read()
        for k, v in doc["records"].items():
            self.assertEqual(v["report"]["mode"], k)
            self.assertEqual(v["report"]["captures"], 65536)
        with tempfile.TemporaryDirectory() as path:
            bad = Path(path) / "proof"
            doc["records"]["mixed"]["report"]["physical"] = True
            bad.write_text(json.dumps(doc))
            with patch.object(gateproof, "PROOF", bad):
                self.assertRaises(ValueError, gateproof.read)

    def test_reports(self):
        for key in g.LAYOUTS:
            record, h, graphs, status = receipt.read(key)
            self.assertEqual(set(status), set(g.SHIFT))
            self.assertTrue(all(x["isolated_pass"] for x in status.values()))
            for tag in g.SHIFT:
                self.assertEqual(graphs[tag]["gds"], h["variants"][tag]["gds"])
            files = {f: (g.HERE / key / f).read_bytes() for f in receipt.FILES}
            doc = json.loads(files["east-checks.json"])
            doc["devices"]["width"]["match"] = True
            self.assertFalse(physical.assess(doc)["isolated_pass"])
            files["east-checks.json"] = json.dumps(doc).encode()
            self.assertRaises(ValueError, receipt.summary, key, record, files)
