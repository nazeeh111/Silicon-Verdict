"""Check the price proof and reject broken schedules independently of hashes."""

import unittest
from itertools import pairwise

from . import certificate as c


class Spread(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.word = 65357
        cls.price, cls.edits = c.source(cls.word)
        cls.steps = c.decode(cls.edits)
        cls.base = c.original()[0]

    def test_disconnect_only_once(self):
        # Two edge changes restore connectivity before the last state.
        # A checker that only inspects the first and last states will miss it.
        edges = [(0, 3, 0, 1), (0, 3, 2, 3), (0, 1, 1, 2), (2, 3, 3, 0)]
        with self.assertRaisesRegex(ValueError, "disconnected at 1"):
            c.connected(4, 3, edges)
        c.connected(4, 3, [*edges, (1, 2, 2, 0)])

    def test_small_temporal_graphs(self):
        # Direct graph search on all 64 undirected four-node graphs.
        from itertools import combinations

        all_edges = list(combinations(range(4), 2))
        for mask in range(64):
            edges = [(i, j) for k, (i, j) in enumerate(all_edges) if mask >> k & 1]
            reached = {0}
            for _ in range(4):
                for i, j in edges:
                    if i in reached or j in reached:
                        reached.update((i, j))
            all_times = [
                (0, 1, 0, 1),
                (0, 1, 1, 2),
                (0, 1, 2, 3),
                *((1, 3, i, j) for i, j in edges),
            ]
            if len(reached) == 4:
                c.connected(4, 3, all_times)
            else:
                with self.assertRaisesRegex(ValueError, "at 1"):
                    c.connected(4, 3, all_times)

    def test_missing_or_invalid_edit(self):
        for text in (
            "",
            "1 2 0",
            "2 33 33 0\n",
            "0 0\n",
            "1 -3 0\n",
            "1 2 1 7\n",
            "1 65536 0\n",
        ):
            with self.assertRaises(ValueError):
                c.decode(text)
        test = c.Visits(self.word)
        with self.assertRaisesRegex(ValueError, "bad path"):
            test.step([self.word], [])
        with self.assertRaisesRegex(ValueError, "absent arc"):
            test.remove(0, 0)
        with self.assertRaisesRegex(ValueError, "illegal new arc"):
            test.put(0, 0)
        with self.assertRaisesRegex(ValueError, "duplicate source"):
            test.put(0, 65535)

    def test_bad_price(self):
        with self.assertRaisesRegex(ValueError, "price range"):
            c.line(self.word, bytes([16]) * c.N)
        with self.assertRaises(ValueError):
            c.line(self.word, bytes(c.N))
        with self.assertRaisesRegex(ValueError, "price vectors"):
            c.prove_lines(self.word, self.price[:-1])
        # Give every target zero and each source three except one unpriced
        # row whose low-byte neighbors violate the single-match inequality.
        t = bytearray([3]) * c.N
        t[939] = 0
        with self.assertRaisesRegex(ValueError, "single match"):
            c.line(self.word, t)
        with self.assertRaisesRegex(ValueError, "low byte pair"):
            c.line(self.word, bytes([1]) * c.N)

    def test_order_even_at_saturation(self):
        state = c.Visits(self.word)
        for k, (path, swaps) in enumerate(self.steps, 1):
            state.step(path, swaps)
            if k in (1, 7, 8, 9, 431, 432):
                words = state.order(k)
                self.assertEqual(len(words), c.N + k)
                self.assertEqual(state.cost, 97869 + min(2 * k, 8 + k, 440))
        self.assertEqual(len(self.steps), 432)
        words = state.order(c.LIMIT)
        self.assertEqual(len(words), c.N + c.LIMIT)
        self.assertEqual(words.count(self.word), 1 + c.LIMIT)
        self.assertEqual(words[0], 0)
        with self.assertRaises(ValueError):
            state.order(431)

    def test_adverse_order(self):
        for w in c.WORDS:
            self.assertEqual(c.gain(w, w), 0)
            with self.assertRaises(ValueError):
                c.materialize(w, c.LIMIT + 1)
        with self.assertRaises(ValueError):
            c.source(0)
        self.assertTrue(all(c.gain(i, j) >= 1 for i, j in pairwise(self.base)))

    def test_only_armed_cycles(self):
        base = c.Visits(self.word)
        path, swaps = self.steps[0]
        base.step(path, swaps)
        self.assertEqual(base.cost, 97871)
        i = self.base[5]
        j = base.to[i]
        with self.assertRaisesRegex(ValueError, "absent arc"):
            base.remove(i, (j + 1) % c.N)
        with self.assertRaisesRegex(ValueError, "bad path"):
            base.step([i, i], [])


if __name__ == "__main__":
    unittest.main()
