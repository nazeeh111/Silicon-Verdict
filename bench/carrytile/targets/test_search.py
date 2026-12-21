"""Small counterexamples and full archived data checks. No device access."""

import json
import unittest

from . import check, search


class Solutions(unittest.TestCase):
    def test_all(self):
        raw = search.TABLE.read_bytes()
        findings = check.verify()
        self.assertEqual(
            (findings["eligible_lanes"], findings["unavailable_lanes"]), (6885, 243)
        )
        self.assertEqual([findings["exposed_bits"], findings["union_bits"]], [620, 720])
        self.assertEqual(search.digest(raw), check.WORDS)

    def test_examples(self):
        examples = json.loads(search.TABLE.read_bytes())["examples"]
        for rule in search.RULES:
            self.assertEqual(search.paper(rule), examples[rule])
        self.assertEqual(examples["strict"]["exposed"], 4)
        x = examples["modular"]
        self.assertEqual(
            (x["a"], x["q"], x["exposed"]), (0xE10F0F0F, [0x9EF0F0F0, 0x1EF0F0F0], 8)
        )
        self.assertEqual(x["optimal"], 1715000)
        _, rows = check.read_paths()
        for name in ("a", "feasible", "optimal", "exposed"):
            with self.subTest(key=name), self.assertRaises(ValueError):
                check.validate_example("modular", {**x, name: x[name] ^ 1}, rows)

    def test_changed_count_and_impossible(self):
        left = 0
        q = (1 << 31) - 1
        mask = 7 << 29
        inputs = (left, q)
        for rule in search.RULES:
            sets = check.candidates(left, q, q, check.bits(mask), rule)
            bank = search.options(inputs, mask, q, rule)
            floors = [4, 4, 4, 3]
            chosen = search.choose(bank, floors)
            check.audit_choice(sets, floors, chosen, q, q)
            for key in ("feasible", "exposed", "optimal", "a", "q"):
                with self.subTest(key=key, rule=rule), self.assertRaises(ValueError):
                    check.audit_choice(
                        sets, floors, {**chosen, key: chosen[key] ^ 1}, q, q
                    )
            check.audit_choice(sets, [5] * 4, None, q, q)
            with self.assertRaises(ValueError):
                check.audit_choice(sets, [5] * 4, chosen, q, q)


if __name__ == "__main__":
    unittest.main()
