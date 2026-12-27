"""Exercise the public timing inputs and detect swapped commands and damaged replies."""

import lzma
import tempfile
import unittest
from pathlib import Path

from . import directional as d
from . import routed


class Routes(unittest.TestCase):
    def test_same_inputs_and_queries(self):
        for mode in d.LAYOUTS:
            with self.subTest(mode=mode):
                doc, net, sdc, spef = d.package(mode)
                census = doc["registers"]
                self.assertIn(b"module tt_um_silicon_verdict", net)
                self.assertIn(b"-period 125.0000", sdc)
                self.assertIn(b"*D_NET", spef)
                original = routed.program(census, "arithmetic", setting=0).splitlines()
                for m in d.MASKS:
                    lines = d.script(census, "arithmetic", mask=m).splitlines()
                    self.assertEqual(
                        {t.split(" > ")[1] for t in lines if " > " in t},
                        d.expected(),
                    )
                    control = []
                    for line in lines:
                        if "_to " in line:
                            edge = line.split("_to ")[0].split(" -")[-1]
                            self.assertIn(edge, ["rise", "fall"])
                            self.assertTrue(line.endswith("_" + edge + ".json"))
                            self.assertIn(
                                line.replace(f" -{edge}_to ", " -to ").replace(
                                    "_" + edge + ".json", ".json"
                                ),
                                original,
                            )
                        else:
                            control.append(line)
                    delta = [
                        (a, b) for a, b in zip(control, original, strict=True) if a != b
                    ]
                    self.assertEqual(len(delta), m.bit_count())
                    self.assertEqual(
                        [a.split("{")[1].split("/")[0] for a, b in delta],
                        [census["state"][102 + i] for i in (0, 1) if (m >> i) & 1],
                    )
                    self.assertTrue(
                        all(a.replace(" 1 ", " 0 ", 1) == b for a, b in delta)
                    )
                for m in (True, 1.0, -1, 4):
                    with self.assertRaises(ValueError):
                        d.script(census, "arithmetic", mask=m)
                with self.assertRaises(ValueError):
                    d.script(census, "bypass", mask=0)

    def test_no_trailing_input(self):
        raw = lzma.compress(b"test")
        self.assertEqual(d.xz(raw, 4), b"test")
        for extra, limit in ((b"x", 4), (raw, 4), (b"", 3)):
            with self.assertRaises(ValueError):
                d.xz(raw + extra, limit)

    def test_lossless(self):
        packet = {
            n: {x: (str(n % 2) + x).encode() for x in d.expected()} for n in d.MASKS
        }
        table, blob = d.encode(packet)
        self.assertEqual((len(table), len(set(table.values()))), (56, 28))
        self.assertEqual(d.decode(table, blob), packet)
        for broken in (blob[:-1], blob + b"math", blob + blob):
            with self.assertRaises((ValueError, lzma.LZMAError)):
                d.decode(table, broken)
        for keys in ({}, dict(table, other="invalid")):
            with self.assertRaises(ValueError):
                d.decode(keys, blob)
        left, right = sorted(table)[:2]
        table[left], table[right] = table[right], table[left]
        with self.assertRaises(ValueError):
            d.decode(table, blob)

    def test_real_files_bound_to_the_correct_layout(self):
        mode, other = d.LAYOUTS[:2]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for ext in (".v.xz", ".spef.xz"):
                (root / (mode + ext)).write_bytes(
                    (d.HOME / "inputs" / (other + ext)).read_bytes()
                )
            (root / "clock.sdc").write_bytes(
                (d.HOME / "inputs" / "clock.sdc").read_bytes()
            )
            with self.assertRaisesRegex(ValueError, "different design"):
                d.package(mode, root)


if __name__ == "__main__":
    unittest.main()
