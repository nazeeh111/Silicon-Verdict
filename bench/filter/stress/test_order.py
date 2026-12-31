"""A pre-route check of the missing-entry and blocked-rival ambiguities."""

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import decision
import order

LABELS = ["A", "B", "C", "D"]
SEEDS = [17, 53, 97]


class Contract(unittest.TestCase):
    def test_blocking(self):
        a = order.declared(LABELS, SEEDS)
        for s in SEEDS:
            a["A"][str(s)] = [[100, 100]]
        a["B"]["17"] = [[100, 100]]
        self.assertIn("A", decision.blocks(a, decision.DEFAULT)["B"])
        self.assertEqual(order.priority(a, LABELS), ["B", "53"])
        self.assertEqual(decision.stage(a)["next"], ["C", "17"])
        self.assertEqual(order.next_seed(a, order.weakest(a)), ["C", "17"])

    def test_missing(self):
        like = {
            m: {
                str(seed): [[120, 0]] if m != "A" else [[100, 0]]
                for seed in reversed(SEEDS)
            }
            for m in reversed(LABELS)
        }
        job = like["A"].pop("97")
        with self.assertRaisesRegex(ValueError, "missing"):
            order.declared(LABELS, SEEDS, like)
        like["A"]["97"] = []
        self.assertEqual(
            decision.stage(order.declared(LABELS, SEEDS, like))["status"], "continue"
        )
        like["A"]["97"] = job
        normalized = order.declared(LABELS, SEEDS, like)
        self.assertEqual(list(normalized), LABELS)
        self.assertEqual(list(normalized["A"]), list(map(str, SEEDS)))
        self.assertEqual(decision.stage(normalized)["choice"], "A")
        for mode in ("nominal", "adaptive", "declared", "scalar", "enumerate"):
            self.assertEqual(
                order.replay(normalized, mode, {}),
                order.replay(
                    order.declared(
                        LABELS, SEEDS, json.loads(json.dumps(like, sort_keys=True))
                    ),
                    mode,
                    {},
                ),
            )


if __name__ == "__main__":
    unittest.main()
