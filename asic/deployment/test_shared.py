import unittest
from copy import deepcopy

from . import conditional, shared, targets


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = targets.check()

    def test_margins(self):
        periods = [[1000, 2000, 51001, 53000]] * 6
        self.assertTrue(conditional.margins(periods, [-49001] * 6, 0)["clear"])
        r = conditional.margins(periods, [-49000] * 6, 0)
        self.assertFalse(r["clear"])
        self.assertTrue(r["positive"])
        self.assertFalse(conditional.margins(periods, [0] * 6, 1)["positive"])
        bad = [*periods[:5], [1, 2, 3, None]]
        self.assertEqual(conditional.margins(bad, [0] * 6, 0)["status"], "unresolved")

    def test_missing(self):
        record = targets.selected(self.book)
        self.assertEqual(len(record), 27)
        empty = {
            s: {k: '{"checks":[]}' for k in conditional.requests(self.book, s)}
            for s in shared.panel.SIDES
        }
        results, table = conditional.analyze(self.book, empty)
        self.assertEqual(results["counts"], {"missing": 648})
        self.assertEqual(len(table.splitlines()), 649)
        self.assertFalse(
            any(v["clear"] or v["joint"] for v in results["cases"].values())
        )
        empty["base"].popitem()
        with self.assertRaisesRegex(ValueError, "inventory"):
            conditional.analyze(self.book, empty)

    def test_replacement(self):
        data = deepcopy(self.book)
        group = data["arms"]["compiler"]
        group["target"]["ab"][0] ^= 1
        with self.assertRaisesRegex(ValueError, "command"):
            targets.selected(data)
        rows = deepcopy(self.book)
        rows["arms"]["digits"]["draw"][0]["paths"]["base"][0]["path"][0][1] ^= 1
        with self.assertRaisesRegex(ValueError, "input"):
            targets.selected(rows)
