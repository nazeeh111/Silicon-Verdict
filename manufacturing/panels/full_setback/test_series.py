"""Controls for the unchanged 420 nm clearance and the complete trial record."""

import json
import unittest

from manufacturing.records import digest

from . import inputs as I
from . import series as s


class Setback(unittest.TestCase):
    def test_grid_size_and_boundary(self):
        x, y = I.WIDTH - 420, I.HEIGHT - 420
        a = (420, 420, 1420, 1420)
        b = (x - 5000, y - 5000, x, y)
        s.proof([a, b], [])
        for bad in [
            (415, 420, 1420, 1420),
            (420, 415, 1420, 1420),
            (420, 420, 1415, 1420),
            (420, 420, 1423, 1420),
            (x - 5005, y - 5000, x, y),
            (x - 4200, y - 1400, x + 5, y),
            (x - 4200, y - 1400, x, y + 5),
        ]:
            with self.subTest(shape=bad), self.assertRaises(ValueError):
                s.proof([bad], [])
        with self.assertRaises(ValueError):
            s.proof([a, a], [])

    def test_diagonal(self):
        a = (420, 420, 1420, 1420)
        good = (1670, 1760, 2670, 2760)
        bad = (1670, 1755, 2670, 2755)
        s.proof([a], [good])
        s.proof([a, good], [])
        s.proof([a, (1840, 420, 2840, 1420)], [])
        with self.assertRaises(ValueError):
            s.proof([a], [bad])
        with self.assertRaises(ValueError):
            s.proof([a, bad], [])
        with self.assertRaises(ValueError):
            s.proof([a, (1835, 420, 2835, 1420)], [])

    def test_auditable_trace(self):
        a = (420, 420, 1420, 1420)
        b = (420, 420, 1425, 1420)
        c = (1840, 420, 2840, 1420)
        lines = [
            "move 0 1 1 5000",
            "420 420 1420 1420",
            "420 420 1425 1420",
            "round 0 1000 800 4 0 1 1 1 1 1005000",
            "final 1 1005000",
            "420 420 1425 1420",
        ]
        buf = ("\n".join(lines) + "\n").encode()
        rec = s.parse([a], buf)
        menu = [(200, 160, 4, 0)]
        self.assertEqual(s.phases([], [a], menu, rec), [[b]])
        with self.assertRaises(ValueError):
            s.phases([c], [a], menu, rec)
        with self.assertRaises(ValueError):
            s.phases([], [a], [(200, 160, 4, 1)], rec)
        with self.assertRaises(ValueError):
            s.parse([a], buf + b"final 0 0\n")
        for edit in (b"1", b"0", b"-1"):
            with self.assertRaises(ValueError):
                s.phases(
                    [],
                    [a],
                    menu,
                    s.parse([a], buf.replace(b" 5000\n", b" " + edit + b"\n")),
                )
        with self.assertRaises(ValueError):
            s.replace({a}, [c], [b])
        with self.assertRaises(ValueError):
            s.replace({a, c}, [a], [c])

    def test_ledger(self):
        buf = s.RECORD.read_bytes()
        self.assertEqual(
            digest(buf),
            "e47252bea84d22de9f34853dec8d4a774145ab838caa8e800c6beea94ee7d90a",
        )
        record = json.loads(buf)
        self.assertEqual(record["solver"], s.bind(s.SOURCES))
        self.assertEqual(record["plan"], digest((I.HERE / "plan.md").read_bytes()))
        self.assertEqual(record["decision"], "HOLD")
        self.assertFalse(
            record["approved"] or record["physical"] or record["integrated"]
        )
        self.assertEqual(len(record["history"]), 32)
        self.assertEqual(record["result"]["rectangles_sha256"], s.BEST)
        self.assertEqual(record["history"]["start"]["deficit_nm2"], 33317865)
        self.assertEqual(record["result"]["deficit_nm2"], 15077440)
        self.assertTrue(
            all(
                v["deficit_nm2"] == I.TARGET - v["coverage_nm2"] > 0
                and v["meets"] is False
                for v in record["history"].values()
            )
        )
        self.assertEqual(
            sum(r["checked"] for k in s.WAVES for r in record["trials"][k]["passes"]),
            21176,
        )


if __name__ == "__main__":
    unittest.main()
