"""Adversarial controls for sparse replay, auditable counts and strict choices."""

import itertools
import unittest
from fractions import Fraction as Q
from unittest.mock import patch

from . import audit, direct, evaluate
from .test_forms import tiny


def flat(lo, score, hi):
    row = (7, 7, 8, lo, hi, score)
    return row + row


class Choices(unittest.TestCase):
    def test_boundary(self):
        for edges in ((3, 4, 0), (4, 4, None), (5, 4, None)):
            p, q, answer = edges
            rows = [flat(1, 2, p), flat(q, 6, 7)]
            self.assertEqual(evaluate.proof(rows), answer)
            self.assertEqual(audit.interval_proof([(1, p), (q, 7)]), answer)
        for bad in ([], [(1, 2)], [(9, 2), (3, 3)], [(-1, 5), (3, 6)]):
            self.assertRaises(ValueError, audit.interval_proof, bad)
        self.assertIsNone(evaluate.proof([flat(1, 1, 1), flat(2, 3, 4), flat(1, 1, 1)]))
        self.assertEqual(
            evaluate.proof([flat(3, 4, 6), flat(1, 1, 2), flat(4, 4, 5)]), 1
        )

    def test_price(self):
        winner = flat(3, 4, 4)
        other = list(flat(6, 6, 8))
        other[-1] = 8
        self.assertEqual(evaluate.gap([winner, other], 1, (0,)), (2, 4))
        self.assertEqual(audit.debit([(4, 4), (6, 8)], 1, (0,)), (2, 4))
        self.assertRaises(ValueError, audit.debit, [(1, 3), (3, 4)], 1, (0,))
        self.assertEqual(audit.winners([(3, 7), (8, 9)]), (0,))
        self.assertEqual(audit.winners([(5, 5), (5, 5), (8, 11)]), (0, 1))
        for bad in ([], [(1, 2), (2, 4)], [(1, 2), (1, 2)], [(4, 3)]):
            self.assertRaises(ValueError, audit.winners, bad)

    def test_corruption(self):
        with patch.object(audit, "TRAIN_HASH", "0" * 64):
            self.assertRaises(ValueError, audit.records, "four")
        with patch.dict(audit.PINS, {"exchange4": "0" * 64}):
            self.assertRaises(ValueError, audit.records, "exchange4")
        fake = {k: [(1, 1), (2, 2)] for k in audit.KINDS}
        fake["lower"] = [(2, 3), (2, 2)]
        selection = {"fixed": 0, "numerator": 0}
        self.assertRaises(ValueError, audit.vote, fake, selection, 0)
        fake["lower"] = [(4, 3), (2, 2)]
        self.assertRaises(ValueError, audit.vote, fake, selection, 0)

    def test_tied_policy_and_price(self):
        grid = [dict(audit.tally(), numerator=i, ties=0) for i in range(17)]
        fixed = [audit.tally(), audit.tally()]
        q = [(7, 7), (4, 4)]
        for i, entry in enumerate(fixed):
            audit.accumulate(entry, i, (1,), q)
        for i, entry in enumerate(grid):
            audit.accumulate(entry, int(i >= 4), (1,), q)

        def export(entries):
            return [{**v, "choices": v["choices"].hexdigest()} for v in entries]

        t = {
            "training_words": 16568,
            "full_ties": 12,
            "best_numerators": list(range(4, 17)),
            "best_fixed": ["b"],
            "grid": export(grid),
            "fixed": export(fixed),
            "choice": {"fixed": "b", "denominator": 16, "numerator": 4},
        }
        args = (t, ["a", "b"], grid, fixed, 16568, 12)
        audit.verify_training(*args)
        t["choice"]["numerator"] = 8
        self.assertRaisesRegex(ValueError, "tiebreak", audit.verify_training, *args)
        t["choice"]["numerator"] = 4
        t["grid"][5]["total"] = [1, 2]
        self.assertRaisesRegex(ValueError, "losses", audit.verify_training, *args)
        t["grid"][5]["total"] = [0, 0]
        t["best_fixed"] = ["a"]
        self.assertRaisesRegex(ValueError, "optimum", audit.verify_training, *args)

    def test_examples(self):
        self.assertEqual(audit.control(33, 222), (56865, "test", 6))
        self.assertEqual(audit.control(0, 0), (0, "train", 0))
        seq = "BEFORE 10 010\nAFTER 10 111\nCOMPLETE\n"
        self.assertEqual(direct.received(seq, 3, [10]), {"10": ["010", "111"]})
        for bad in (
            seq.replace("010", "x10"),
            seq.replace("111", "11"),
            seq.replace("10 ", "12 "),
            seq[:-6],
            seq + seq,
        ):
            self.assertRaises(ValueError, direct.received, bad, 3, [10])

    def test_dense_inverse_and_shunts(self):
        model = tiny()
        self.assertRaises(ValueError, direct.terms, model)
        model.update(diagonal=[5, 7], floating=["a", "b"], mutual=[[0, 1, 3]])
        system = direct.terms(model)
        for x, y in itertools.product(range(-1, 2), repeat=2):
            i, d, g, lo, hi, q = direct.values(model, system, [x, y])
            self.assertEqual(i, 5 * x * x + 8 * y * y)
            self.assertEqual(g, i - 6 * x * y)
            self.assertEqual(lo, 3 * (x - y) ** 2 + y * y)
            self.assertEqual(hi, 6 * (x - y) ** 2 + y * y)
            self.assertEqual(d, Q(51, 13) * (x * x + y * y) + y * y)
            self.assertEqual(q, Q(51, 13) * (x - y) ** 2 + y * y)
        model["sources"]["X"][0] = 4
        self.assertRaises(ValueError, direct.values, model, direct.terms(model), [0, 1])
        self.assertRaises(ValueError, direct.inverse, [[1, -1], [-1, 1]])


if __name__ == "__main__":
    unittest.main()
