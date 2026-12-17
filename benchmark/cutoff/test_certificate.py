"""Try to break the independent proof and decision audit without using test outcomes."""

import copy
import json
import unittest

import certificate as audit
import policy


class Exports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.document = audit.load("proofs")
        cls.catalog = cls.document["proofs"]

    def examples(self):
        for task, answer in self.catalog.items():
            for name, proof in {
                **answer["formal"],
                "witness": answer["witness"],
            }.items():
                yield {
                    **copy.deepcopy(proof),
                    "strategy": name,
                    "source": self.document["evidence_sha256"],
                    "task": task,
                    "unit": "fs",
                    "approved": False,
                    "physical": False,
                }

    def test_entire_cohort_and_nonessential_observations(self):
        count = masked = 0
        for proof in self.examples():
            paid = proof["calls"]
            self.assertEqual(audit.match_export(proof, self.catalog), paid)
            count += 1
            for j in range(paid):
                shorter = copy.deepcopy(proof)
                shorter["trace"].pop(j)
                shorter["calls"] -= 1
                try:
                    audit.blind(shorter)
                except ValueError:
                    with self.assertRaises(ValueError):
                        audit.match_export(shorter, self.catalog)
                else:
                    self.assertEqual(audit.match_export(shorter, self.catalog), paid)
                    masked += 1
        self.assertEqual(count, 440)
        self.assertGreater(masked, 0)

    def test_counterfeit_value_and_permutation_can_still_prove_same_answer(self):
        proof = next(self.examples())
        # Alter a non-limiting delay below the known maximum. Both endpoint
        # tests still hold, but the delay did not occur in this workflow.
        j = next(
            i
            for i, (m, _, x) in enumerate(proof["trace"])
            if m == proof["winner"] and x < proof["optimum"]
        )
        forged = copy.deepcopy(proof)
        forged["trace"][j][2] -= 1
        reordered = copy.deepcopy(proof)
        t = reordered["trace"]
        t[0], t[1] = t[1], t[0]
        for invalid in (forged, reordered):
            self.assertTrue(audit.blind(invalid))
            with self.assertRaisesRegex(ValueError, "ordered"):
                audit.match_export(invalid, self.catalog)

    def test_metadata_and_types(self):
        proof = next(self.examples())
        for k, v in (
            ("task", "k0x0"),
            ("task", list(self.catalog)[1]),
            ("task", []),
            ("source", "0" * 64),
            ("strategy", "revised"),
            ("strategy", None),
            ("unit", "ps"),
            ("approved", 0),
            ("physical", True),
            ("calls", float(proof["calls"])),
            ("measured_devices", 1),
            ("winner", ["fold"]),
            ("optimum", proof["optimum"] + 1),
        ):
            with self.subTest(field=k), self.assertRaises(ValueError):
                audit.match_export({**proof, k: v}, self.catalog)
        for key in proof:
            with self.assertRaises(ValueError):
                audit.match_export(
                    {k: v for k, v in proof.items() if k != key}, self.catalog
                )
        with self.assertRaisesRegex(ValueError, "duplicate"):
            audit.decode_proof(b'{"physical":true,"physical":false}')

    def test_other_strategy_same_task(self):
        for proof in self.examples():
            source = self.catalog[proof["task"]]["formal"]["adaptive"]
            if proof["calls"] == source["calls"] and proof["trace"] != source["trace"]:
                with self.assertRaises(ValueError):
                    audit.match_export({**proof, "strategy": "adaptive"}, self.catalog)
                return
        self.fail("no distinct schedules found")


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
