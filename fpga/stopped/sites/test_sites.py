"""Exercise the independent packing reader and challenge discriminators."""

import itertools
import json
import unittest

from firmware import fourway as fw
from fpga.stopped import protocol

from . import check as c
from . import program as p
from . import simulate


class Protocol(unittest.TestCase):
    def test_cost_and_comparisons(self):
        self.assertEqual(c.prove_budget(), 19)
        self.assertEqual(c.verify()["four"]["new"], (64, 19))
        self.assertEqual(p.compare(), c.programs()[0])

    def test_mask_rows_and_bit_codes(self):
        rows = c.programs()[1]["new"]
        self.assertEqual(len(rows), 4)
        self.assertEqual(
            len({tuple(row[1] >> i & 1 for row in rows) for i in range(8)}), 8
        )
        for a, b, n, mask, addr, val in rows:
            self.assertEqual(val ^ b, 255)
            if n:
                self.assertEqual((21 * a + 25 * b) % 256, 255 - b)
        for name in c.MODES:
            for trial in range(4):
                less = rows.copy()
                less[trial] = less[trial][:4]
                x = c.census(*c.history(name, less), 4)
                self.assertLess(x["identified"], 64)
                if trial < 3:
                    less = [row.copy() for row in rows]
                    less[trial][2] = 0
                    x = c.census(*c.history(name, less), 4)
                    self.assertLess(x["identified"], 64)
                    self.assertEqual(x["edges"], 18)

    def test_wire_against_independent_driver(self):
        for mode in c.MODES:
            for series in c.programs()[1].values():
                vectors, edges, data = c.history(mode, series)
                packets = p.encode(mode, series)
                stream = list(p.sequence(mode, packets))
                self.assertEqual(edges, sum(t.count for t, *_ in stream))
                self.assertEqual(
                    data, b"".join(a + b + d + f for _, a, b, d, f, _ in stream)
                )
                self.assertEqual(
                    vectors,
                    [
                        "".join(str((v[-1] >> i) & 1) for v in stream)
                        for i in range(144)
                    ],
                )

    def test_index_permutation(self):
        codes, _, wire = c.history("four", c.programs()[1]["new"])

        def pack(traces):
            return b"".join(
                sum(int(t[i]) << n for n, t in enumerate(traces)).to_bytes(18, "little")
                for i in range(20)
            )

        fake = [(1, 2 + y // 8, y % 8, "n" + str(y + 1)) for y in range(144)]
        raw = pack(codes[::-1])
        rows = c.bind("four", fake, wire, raw)
        self.assertEqual([r["index"] for r in rows], [143 - i for i in range(48, 112)])
        for bad in [
            raw[:-1],
            raw + raw,
            bytes(360),
            pack([*codes[:49], codes[48], *codes[50:]]),
        ]:
            with self.assertRaises(ValueError):
                c.bind("four", fake, wire, bad)
        with self.assertRaises(ValueError):
            c.bind("four", fake, wire[:-1] + bytes([wire[-1] ^ 4]), raw)
        with self.assertRaises(ValueError):
            c.bind("four", [fake[0], *fake[:-1]], wire, raw)
        with self.assertRaises(ValueError):
            c.bind("exchange4", fake, wire, raw)

    def test_ambiguous_or_partial_probe(self):
        for body in (
            b"",
            b"module x;",
            b"  /* FF 1 1 1 */ always @(posedge BURST) if (n2) n1 <= z;\n" * 144,
        ):
            with self.assertRaises(ValueError):
                c.sites(body)
        for log in ("", "HELD " + "0" * 36 + "\n", "FRAME 0 x\n" * 63):
            with self.assertRaises(ValueError):
                simulate.read(log)

    def test_legal_controls(self):
        for n, slot in itertools.product(range(4), (0, 6, 14)):
            t = [[205, 2, n, 5, slot, 73]]
            wire = c.history("four", t)[2]
            expected = protocol.expected("four", fw.packet("four", 0, *t[0]))[-1][1]
            self.assertEqual(wire[-17:-1], expected)
        for prefix in ([-1, 0, 1, 0], [0, 0, 4, 0], [1, 0, 0, 16], [0, 0, 1, 0, 15, 1]):
            with self.assertRaises(ValueError):
                c.history("four", [prefix])

    def test_control_flips(self):
        plan = json.loads((c.HERE / "program.json").read_text())
        slots = [t[4] for t in plan["steps"]]
        for mode in c.MODES:
            seen = {c.ROLES[x - 6] ^ c.MODES.index(mode) for x in slots}
            self.assertEqual(len(seen), 4)


if __name__ == "__main__":
    unittest.main()
