"""Independent checks of the F schedule, exact counts and archived source identities."""

import csv
import hashlib
import json
import unittest
from decimal import Decimal
from fractions import Fraction
from itertools import product

from manufacturing.records import digest, formatted

from . import bounds, mapping, pins
from . import visibility as v
from .design import HERE, MODES, TABLE, WIDTHS


class Encoded(unittest.TestCase):
    def test_lower_bounds(self):
        for size in range(1, 6):
            for w in range(size + 1):
                self.assertEqual(
                    bounds.brute_force(size, w),
                    (bounds.fixed(w, size), bounds.adaptive(w, size)),
                )
        for w in range(33):
            self.assertEqual(bounds.fixed(w), v.lower_bound(w))
            self.assertLessEqual(bounds.adaptive(w), bounds.fixed(w))
        for fn, w in ((bounds.fixed, 7), (bounds.adaptive, 8)):
            self.assertLess(fn(w - 1), Fraction(199, 200))
            self.assertGreaterEqual(fn(w), Fraction(199, 200))

    def test_class_count_and_order(self):
        doc = json.loads((mapping.RECORDS / "coverage.json").read_bytes())
        self.assertEqual(doc["decision"], "HOLD")
        self.assertIs(doc["approved"], False)
        self.assertIs(doc["physical"], False)
        # Compute the number of unconstrained Q assignments by counting
        # satisfying two-bit patterns, without calling the bound functions.
        with TABLE.open(newline="") as f:
            rows = [r for r in csv.DictReader(f) if r["layout"].endswith("-matched")]
        self.assertEqual(len(rows), 396)
        for mode, w, corner in product(MODES, WIDTHS, ("ff", "tt", "ss")):
            total = 0
            for r in rows:
                if r["layout"] != mode + "-matched" or r["corner"] != corner:
                    continue
                targets = [int(r[f"bit{i}"]) for i in (0, 1)]
                bits = sorted(set(targets))
                good = 0
                for values in product((0, 1), repeat=len(bits)):
                    q = dict(zip(bits, values, strict=True))
                    good += all(
                        j < w or q[j] == int(r[f"start{i}"])
                        for i, j in enumerate(targets)
                    )
                total += int(r["total"]) * good // (2 ** len(bits))
            result = doc["panels"][mapping.name(mode, w)]["exact"][corner]
            self.assertEqual(total, int(result["count"]))
            self.assertEqual(Fraction(total, 1 << 65), Fraction(result["fraction"]))

    def test_reference_stream_and_challenge(self):
        expected = []
        for i in range(256):
            value = hashlib.sha256(
                ("sv-encoded-v1/" + mapping.REGISTRATION + "/" + str(i)).encode()
            ).hexdigest()
            expected.append(
                (int(value[:8], 16), int(value[8:16], 16), int(value[16:18], 16) % 2)
            )
        self.assertEqual(list(v.draw()), expected)
        for mode, w in product(MODES, WIDTHS):
            panel = list(v.cases(mode, w))
            self.assertEqual(len(panel), 454)
            self.assertEqual(
                [(t.a, t.q, t.carry) for group, _, t in panel if group == "reference"],
                expected,
            )
            seen = 0
            for group, _, t in panel:
                before = (t.a + t.q + t.carry) % 2**32
                after = (t.a + t.q + 1 - t.carry) % 2**32
                if group == "challenge" and w == 0:
                    self.assertEqual(t.visible, (0, 0))
                if group == "reference":
                    seen += int(all(t.visible))
                for lane, bit in enumerate(t.indices):
                    self.assertTrue((before ^ after) & (1 << bit))
                    raw = t.loaded[lane]
                    mask = 0 if t.control & (4 << lane) else 2**w - 1
                    self.assertEqual(raw ^ mask, t.q)
                    self.assertEqual(((raw ^ after) >> bit) & 1, t.visible[lane])
                    if bit < w:
                        self.assertEqual((raw >> bit) & 1, (before >> bit) & 1)
            self.assertEqual(
                seen, {0: (89 if mode == "carrytile" else 113), 8: 255, 32: 256}[w]
            )

    def test_bus_and_controls(self):
        for m, w in product(MODES, WIDTHS):
            for a, q, c in (
                (0, 0, 0),
                (0, 0xFFFFFFFF, 0),
                (0xFFFFFFFF, 0, 1),
                (0x7FFFFFFF, 0, 0),
                (0xFFFF00FF, 0x01010100, 1),
            ):
                trial = v.make(m, w, "tt", a, q, c)
                for arm in v.ARMS:
                    steps, response = trial.transaction(arm)
                    self.assertEqual(len(steps), 128)
                    self.assertEqual(sum((s >> 16) & 1 for s in steps), 20)
                    self.assertEqual(steps[:3], [0x10000] * 3)
                    self.assertEqual(steps[72:74], [0x3C1AD] * 2)
                    self.assertEqual(steps[16], steps[17])
                    self.assertEqual(steps[16] >> 8, 0x3C0)
                    self.assertEqual(steps[18:72], steps[74:])
                    self.assertEqual(response[26], 0xF1)
                    self.assertEqual(response[80], 0xF4)
                    self.assertEqual(response[:27], response[27:54][::-1])
                    self.assertEqual(response[54:81], response[81:][::-1])
                    cfg = steps[16] & 255
                    for lane, idx in enumerate(trial.indices):
                        stored = int.from_bytes(
                            response[4 * lane : 4 * lane + 4], "little"
                        )
                        loaded = bytes(
                            step & 255 for step in steps[7 + lane * 4 : 11 + lane * 4]
                        )
                        self.assertEqual(loaded, stored.to_bytes(4, "little"))
                        adv = c if cfg & 64 else 1 - c
                        ref = ((a + q + adv) >> idx) & 1
                        actual = int.from_bytes(
                            response[54 + 4 * lane : 58 + 4 * lane], "little"
                        )
                        self.assertEqual((actual >> idx) & 1, ref)

    def test_identity_and_cost(self):
        root = mapping.RECORDS
        proof = json.loads((root / "proof.json").read_bytes())
        harness = digest((HERE / "transaction.v").read_bytes())
        for mode in MODES:
            costs = {}
            for w in WIDTHS:
                key = mapping.name(mode, w)
                net, r = mapping.recover(root, mode, w)
                record = proof["rows"][key]
                self.assertEqual(digest(formatted(r)), record["map_receipt"])
                self.assertEqual(digest(net), record["net"])
                self.assertEqual(len(record["proof"]["counterexamples"]), 10)
                br = json.loads((root / "symbolic" / (key + ".json")).read_text())
                self.assertEqual(br["proof"]["source"], r["source"])
                self.assertEqual(br["harness"], harness)
                self.assertEqual(br["proof"]["edges"], 20)
                self.assertEqual(len(br["proof"]["counterexamples"]), 4 if w else 2)
                self.assertEqual(br["proof"]["wrong_final_byte"], "unsat")
                self.assertEqual(sum(r["by_cell"].values()), r["cells"])
                costs[w] = Decimal(r["area_um2"])
            self.assertLessEqual(costs[8] * 100, costs[0] * 103)
            self.assertGreater(costs[32] * 100, costs[0] * 103)

    def test_corrupted_trace(self):
        root = mapping.RECORDS / "pins/carrytile-8"
        _, queries = pins.pattern("carrytile", 8)
        raw = pins.readback(root / "rtl.bin.z", 108 * pins.N)
        pins.observe(raw, queries, "rtl")
        for i in (0, 26, 27, 54, 80, 107, -1):
            broken = bytearray(raw)
            broken[i] ^= 1
            with self.assertRaises(ValueError):
                pins.observe(broken, queries, "rtl")
        with self.assertRaises(ValueError):
            pins.observe(raw[:-1], queries, "rtl")


if __name__ == "__main__":
    unittest.main()
