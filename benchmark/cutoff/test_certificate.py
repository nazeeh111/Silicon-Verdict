"""Try to break the independent proof and decision audit without using test outcomes."""

import copy
import json
import unittest

import certificate as audit
import policy


class Extremal(unittest.TestCase):
    def test_endpoints_exact(self):
        order = list(policy.METHODS)
        cost = {m: [11, 14, 10, 15] for m in order}
        proof = {
            "winner": order[0],
            "optimum": 15,
            "calls": 8,
            "trace": [[order[0], j, cost[order[0]][j]] for j in range(4)]
            + [[m, 3, 15] for m in order[1:]],
        }
        self.assertEqual(len(audit.blind(proof)), 8)
        for j in range(8):
            smaller = copy.deepcopy(proof)
            smaller["trace"].pop(j)
            smaller["calls"] -= 1
            with self.assertRaises(ValueError):
                audit.blind(smaller)
        for j in range(8):
            missed = copy.deepcopy(proof)
            missed["trace"].pop(j)
            missed["trace"].append([order[1], 0, 11])
            with self.assertRaisesRegex(ValueError, "unproved"):
                audit.blind(missed)
        for i in (0, 1, 2):
            forged = copy.deepcopy(proof)
            forged["trace"][2][i] = False
            with self.assertRaises(ValueError):
                audit.blind(forged)

    def test_development_replay(self):
        learned = json.loads((audit.DATA / "training.json").read_bytes())
        library, rows = audit.historical()
        for idx, group in enumerate(rows):
            targets = {m: group[m][1] for m in audit.M}
            observed = {m: learned["profiles"][m][idx]["descriptor"] for m in audit.M}
            point = {m: q[:3] for m, q in ((m, library[m][idx]) for m in audit.M)}
            for strategy in policy.STRATEGIES:
                trace = policy.run(
                    observed,
                    lambda name, j, table=targets: table[name][j],
                    learned,
                    strategy,
                )
                audit.verify_query(
                    strategy, trace, point, library, learned["fixed"], targets
                )
            first = policy.run(
                observed,
                lambda name, j, table=targets: table[name][j],
                learned,
                "canonical",
            )
            first["trace"][0], first["trace"][1] = first["trace"][1], first["trace"][0]
            self.assertTrue(policy.verify(first))
            with self.assertRaisesRegex(ValueError, "prefix"):
                audit.verify_query(
                    "canonical", first, point, library, learned["fixed"], targets
                )


if __name__ == "__main__":
    unittest.main()
