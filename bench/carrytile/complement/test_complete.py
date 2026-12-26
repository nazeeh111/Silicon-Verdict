"""Prove the all-bit schedule embeds every prior test in its original order."""

import unittest

from . import complete as C
from . import design
from . import vectors as V


class Coverage(unittest.TestCase):
    def test_membership(self):
        settings = design.load()
        for i in range(792):
            bits = C.mask(i)
            self.assertEqual(V.targets(settings, i) & bits, V.targets(settings, i))
            a, q = settings["rows"][i // 8]["original"]
            before, after = a + q + (i // 4 % 2), a + q + 1 - (i // 4 % 2)
            if not i % 2:
                self.assertEqual(bits, 0)
            elif i % 4 == 3:
                self.assertEqual(bits, 2**32 - 1)
            else:
                self.assertEqual(bits, (before ^ after) & 0xFFFFFFFF)
        for i in (-1, 792, True):
            with self.assertRaises(ValueError):
                C.mask(i)

    def test_trial(self):
        restored = V.streams()
        allbits = C.check()
        self.assertEqual(
            {k for k, v in restored.items() if allbits[k] != v},
            {"masks.hex", "faults.bin"},
        )
        self.assertEqual(len(allbits["masks.hex"].splitlines()), 1584)
        self.assertEqual(len(allbits["faults.bin"]), 4188672)
        self.assertEqual(len(C.bench().splitlines()), len(V.bench().splitlines()))
        bits = sum(int(x, 16).bit_count() for x in allbits["masks.hex"].splitlines())
        self.assertEqual(bits * 2, 38784)
        self.assertEqual(
            [sum(C.mask(i).bit_count() for i in range(j, 792, 4)) for j in (1, 3)],
            [3360, 6336],
        )


if __name__ == "__main__":
    unittest.main()
