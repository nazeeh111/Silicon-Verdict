"""Try invalid correspondences, including one that preserves adjacency."""

import unittest
from copy import deepcopy

from .. import model, record
from . import check


class Correspondence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source, cls.target, cls.cert = check.read("four")

    def test_identity(self):
        result = check.verify(self.source, self.target, self.cert)
        self.assertEqual(
            result,
            {
                "registers": 533,
                "luts": 1633,
                "truth_rows": 15467,
                "sites": 38,
                "renumbered": 30,
            },
        )
        a, b, doc = check.read("exchange4")
        self.assertEqual(check.verify(a, b, doc)["truth_rows"], 15823)
        with self.assertRaisesRegex(ValueError, "unregistered"):
            model.identity("four", "guess")
        with self.assertRaisesRegex(ValueError, "alternative image"):
            model.Gates("four", self.target.source)
        with self.assertRaisesRegex(ValueError, "alternative image"):
            model.Gates("four", self.source.source, origin="linux")
        with self.assertRaisesRegex(ValueError, "explicit native"):
            record.verify("four", origin="linux")

    def test_switched_logic(self):
        changed = deepcopy(self.cert)
        translated = changed["mapping"]
        # Simultaneously exchanging the two register/LUT pairs preserves
        # the unlabelled input graph but changes a Boolean function.
        for (u, v), _ in changed["search"]["tied_blocks"]:
            translated[u], translated[v] = translated[v], translated[u]
        with self.assertRaisesRegex(ValueError, "LUT truth table"):
            check.verify(self.source, self.target, changed)

    def test_inconsistent_labels(self):
        changed = deepcopy(self.cert)
        perm = changed["perm"]
        perm[1], perm[2] = perm[2], perm[1]
        with self.assertRaisesRegex(ValueError, "shared-site order"):
            check.verify(self.source, self.target, changed)
        changed["mapping"]["TX"] = "missing"
        with self.assertRaisesRegex(ValueError, "bijection"):
            check.verify(self.source, self.target, changed)
        for text in ("1'b0 junk", "(1'b1 ? 1'b0 : 1'b1"):
            with self.assertRaisesRegex(ValueError, "expression"):
                check.values(text, lambda k: k, [])

    def test_register_controls(self):
        other = deepcopy(self.target)
        reg = other.regs["TX"]
        other.regs["TX"] = ("BURST", *reg[1:])
        with self.assertRaisesRegex(ValueError, "register input"):
            check.verify(self.source, other, self.cert)
