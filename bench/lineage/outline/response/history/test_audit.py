"""Check that the paired counts distinguish order-only from cross-build differences."""

import unittest
from decimal import Decimal

from . import audit


class History(unittest.TestCase):
    def test_held_record(self):
        record = audit.replay()
        self.assertEqual(
            record["incompatible"],
            {"both": 128, "early_only": 0, "later_only": 0, "neither": 4672},
        )
        self.assertEqual(record["checked_cells"], 19200)
        self.assertEqual(record["between"]["later"], record["between"]["early"])
        self.assertEqual(record["between"]["later"]["different_text"], 714)
        self.assertTrue(
            all(t["different_text"] == 0 for t in record["within"].values())
        )

    def test_mismatch_or_missing(self):
        for mode in ("missing", "hold", "status", "different", "warnings"):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                data, meta = audit.archives.read(
                    audit.p.STAGE, audit.NAMES, prefix=audit.PREFIX, root=audit.ROOT
                )
                d = data["image/record.json"]
                if mode == "missing":
                    d["programs"].popitem()
                elif mode == "hold":
                    d["decision"] = "GO"
                elif mode == "status":
                    next(iter(d["programs"].values()))["finished"] = False
                elif mode == "different":
                    d["scripts"]["later"] = d["scripts"]["early"]
                else:
                    next(iter(d["programs"].values()))["warnings"] = ["unverified"]
                audit.locked(meta, data)

    def test_text_and_strict_holds(self):
        for body in (
            b"",
            b"Startpoint: a\n" * 400,
            b" 20.000000000 slack (MET)\n" * 400,
        ):
            with self.assertRaises(ValueError):
                audit.detailed(body, "min", {})
        a, b = "first", "second"
        z = {
            ("nominal", "ff", "min", "x"): {
                a: (1, Decimal(26), "A"),
                b: (1, Decimal(25), "B"),
            }
        }
        r = audit.comparison(z, a, b)
        self.assertEqual(r["hold_changes"], {"25": 1, "50": 0})
        self.assertEqual(r["different_text"], 1)
        self.assertEqual(r["changed_data_pins"], 1)
        self.assertEqual(r["above_1ps"], 0)


if __name__ == "__main__":
    unittest.main()
