"""Challenge the isolation proof, preservation of zero failures and cost search."""

import unittest
from itertools import product
from unittest.mock import patch

from .. import verify
from . import archive, certificate, evidence, induction, relation
from . import images as im


def brute_force(active, actions):
    exact = []
    for order in product(range(len(actions)), repeat=3):
        alive = active
        cost = 0
        for i in order:
            for survive in actions[i]:
                cost += alive.bit_count()
                alive &= survive
        if not alive:
            exact.append(cost)
    return min(exact), exact.count(min(exact))


class Minimum(unittest.TestCase):
    def test_count_raw_addresses(self):
        # Three disjoint populations require three words. Duplicate one word
        # and change a later mask where a label was already rejected.
        actions = [(60, 63, 63), (60, 60, 63), (59, 55, 63), (63, 47, 31), (61, 62, 63)]
        budget, n = brute_force(63, actions)
        grouped = certificate.profiles(actions, 63)
        self.assertLess(len(grouped), len(actions))
        self.assertEqual(certificate.optima(63, grouped, budget)["triples"], n)
        verify.lower(63, grouped, budget)
        with self.assertRaisesRegex(ValueError, "cheaper"):
            verify.lower(63, grouped, budget + 1)
        with self.assertRaises(ValueError):
            certificate.optima(63, grouped, budget - 1)

    def test_inconclusive_fails(self):
        # z must equal x. A possible contradiction must not pass as a proof.
        rows = [(("x", "z"), ((0, 0), (1, 1)))]
        self.assertEqual(induction.refute(rows, {"x": 0, "z": 1}), 2)
        with self.assertRaises(ValueError):
            induction.refute(rows, {"z": 1})


class Detect(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tr, cls.taps, cls.pairs = im.envelope("original")
        cls.transcript = (evidence.ROOT / "original.txt").read_text()
        cls.item = archive.unpack(cls.transcript)

    def test_weaker_guard(self):
        filt, temp = im.separated("original", self.tr)
        # Moving the excluded code exposes the original forbidden state.
        with (
            patch.object(
                im, "separated", return_value=((filt[0], filt[2], filt[1]), temp)
            ),
            self.assertRaisesRegex(ValueError, "residual"),
        ):
            relation.relation("original", self.tr, self.taps, self.pairs)

    def test_direct(self):
        self.assertEqual(len(im.reachable(self.tr, self.taps)), 6)
        with self.assertRaisesRegex(ValueError, "residual"):
            relation.relation("original", self.tr, self.taps, [(17, 41)])

    def test_bad_start(self):
        raw = self.item["answers.txt"]
        changed = evidence.invalid_counterexample("original", self.tr, raw)
        self.assertTrue(changed)
        with self.assertRaises(ValueError):
            evidence.invalid_counterexample(
                "original", self.tr, raw.replace("\\left", "\\missing")
            )

    def test_wrong_pin(self):
        with self.assertRaisesRegex(ValueError, "switch correspondence"):
            im.fixture("original", self.tr, self.taps[::-1])

    def test_bad_chunk(self):
        with self.assertRaises(ValueError):
            archive.unpack("\n".join(self.transcript.splitlines()[::-1]))
        with self.assertRaises(ValueError):
            archive.unpack(self.transcript[:100])
