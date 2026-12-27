"""Keep the published two-lane witness and reject a mutated probe."""

import unittest

from . import event_simultaneous as ev
from . import read_simultaneous as audit


class EventWitness(unittest.TestCase):
    def test_transfer_example(self):
        links, layouts, _ = audit.load()
        stream, normal, forced, order, views = ev.experiment(
            links["transfer", "carrybase"],
            layouts["transfer/carrybase"]["injections"],
            5,
        )
        self.assertEqual(len(order), 128)
        self.assertEqual(len(forced), 12 * 108)
        self.assertGreaterEqual(views, 12)
        lines = iter(stream.decode().splitlines())
        cursor = 0
        found = {}
        offset = 1584 + 3040
        for i, pos in enumerate(order):
            ident, writes, n = next(lines).split()
            self.assertEqual((int(ident), len(writes)), (i, 44))
            for _ in range(int(n)):
                x, y, w = map(int, next(lines).split())
                self.assertGreaterEqual(w, 1)
                if (x, y) == (4, 34) and pos - offset in (1605, 87):
                    raw = forced[cursor : cursor + 108]
                    original = normal[i * 108 + 54 : i * 108 + 108]
                    self.assertEqual(raw[54:], original)
                    self.assertEqual(raw[:27], raw[53:26:-1])
                    self.assertEqual(
                        [
                            (k, u ^ v)
                            for k, (u, v) in enumerate(
                                zip(raw[:27], original[:27], strict=True)
                            )
                            if u != v
                        ],
                        [(0, 16), (4, 4)],
                    )
                    found[pos - offset] = [raw[0], raw[4]]
                cursor += 108
        self.assertEqual(cursor, len(forced))
        self.assertEqual(found, {1605: [0x4F, 0x5B], 87: [16, 4]})
        self.assertEqual(list(lines), [])

    def test_malformed_pin(self):
        with self.assertRaisesRegex(ValueError, "unexpected port"):
            ev.port_list(["u/A;"])

    def test_reject_bad_capture(self):
        with self.assertRaisesRegex(ValueError, "pin difference"):
            ev.check_probes("six", "carrytile", 1543, b"not-a-sample\n", [12])


if __name__ == "__main__":
    unittest.main()
