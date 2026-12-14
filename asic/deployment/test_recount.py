import unittest

from . import recount as r


class Checks(unittest.TestCase):
    def setUp(self):
        self.frozen = r.read(r.ROOT / "isolated.json")["questions"]
        self.study = {
            s: r.read(r.ROOT / s / "study.json") for s in ("base", "exchange")
        }
        self.paths = {s: r.read(r.ROOT / s / "paths.csv") for s in self.study}
        self.csv = r.read(r.ROOT / "changes.csv")
        self.observed = r.read(r.ROOT / "comparison.json")

    def check(self):
        table = {k: r.endpoints(k, self.paths[k], v) for k, v in self.study.items()}
        return r.compare(table, self.frozen, self.csv, self.observed)

    def test_assignments(self):
        self.assertEqual(self.check()[("compiler", "exchange")], (292486, 292486))
        self.paths["exchange"][0]["method"] = "unrecognized"
        self.assertRaisesRegex(ValueError, "copy", self.check)

    def test_fault(self):
        p = self.paths["base"]
        row = p[1]
        p[1] = p[0]
        self.assertRaisesRegex(ValueError, "duplicate", self.check)
        p[1] = row
        row["period_fs"] = "99999999"
        self.assertRaisesRegex(ValueError, "lane maximum", self.check)

    def test_cost(self):
        self.csv[5]["isolated_excess_fs"] = "0"
        self.assertRaisesRegex(ValueError, "incorrect decision", self.check)

    def test_margins(self):
        self.observed["comparisons"]["ordinary"]["radius_25_ps"] = "first"
        self.assertRaisesRegex(ValueError, "sensitivity", self.check)
