"""Tests on prior and artificial costs. No new placement data are read."""

import copy
import itertools
import random
import unittest
from fractions import Fraction

import cohort as c
import policy as p


def example():
    desc = {
        m: {"ideal": 1400000 + 10 * i, "spread": [0] * 8, "limits": 0}
        for i, m in enumerate(p.METHODS)
    }
    costs = {
        m: [1550000 + i * 5, 1660000 - i * 10, 1700000 + i, 1650000]
        for i, m in enumerate(p.METHODS)
    }
    return {"descriptors": desc, "costs": costs}


def fixture():
    cases = {"k" + str(i) + "x99": example() for i in range(1, 21, 2)}
    return {"profiles": p.profiles(cases), "fixed": p.fit(cases)}


def play(case, model, key):
    asked = []

    def observe(name, j):
        value = case["costs"][name][j]
        asked.append([name, j, value])
        return value

    result = p.run(case["descriptors"], observe, model, key)
    if result["trace"] != asked:
        raise ValueError("hidden observer access")
    return result


class Challenge(unittest.TestCase):
    def test_frame_and_fit(self):
        book, model = c.read()
        all_names = [
            f"k{x}x{y}" for x, y in itertools.combinations(range(97, 128, 2), 2)
        ]
        observed = {r["task"] for r in model["profiles"]["signed"]}
        self.assertEqual(len(observed), 32)
        self.assertEqual(book["sample"], [k for k in all_names if k not in observed])
        self.assertEqual(len(book["programs"]), 88)
        self.assertTrue(set(book["programs"]).isdisjoint(observed))
        # Recover the best historical fixed permutation via explicit cut indices,
        # independent of the policy's training loop.
        tests = {m: [] for m in p.METHODS}
        for j in range(32):
            raw = {m: model["profiles"][m][j] for m in p.METHODS}
            self.assertEqual(len({q["task"] for q in raw.values()}), 1)
            upper = None
            for m in sorted(
                p.METHODS, key=lambda name: raw[name]["descriptor"]["ideal"]
            ):
                prior = raw[m]
                y = [x + prior["descriptor"]["ideal"] for x in prior["discrepancy"]]
                if upper is not None:
                    tests[m].append([k for k, z in enumerate(y) if z >= upper])
                upper = min(upper or p.LIMIT, max(y))
        for m in p.METHODS:
            scores = []
            for order in itertools.permutations(range(4)):
                amount = sum(
                    min([4, *[1 + order.index(u) for u in good]]) for good in tests[m]
                )
                scores.append((amount, list(order)))
            self.assertEqual(min(scores)[1], model["fixed"][m])

    def test_patterns_and_witness(self):
        cfg = fixture()
        rng = random.Random(991)
        for _ in range(45):
            case = example()
            for m in p.METHODS:
                case["costs"][m] = [rng.randrange(1000, 1004) for _ in range(4)]
                case["descriptors"][m]["ideal"] = rng.randrange(1000, 1004)
            floor = p.witness(case)
            self.assertTrue(p.verify(floor))
            self.assertEqual(floor["calls"], 8)
            best = min(max(v) for v in case["costs"].values())
            for method in p.STRATEGIES:
                y = play(case, cfg, method)
                self.assertEqual(y["optimum"], best)
                self.assertEqual(max(case["costs"][y["winner"]]), best)
                self.assertTrue(8 <= y["calls"] <= 20)
            for j in range(8):
                short = copy.deepcopy(floor)
                short["trace"].pop(j)
                short["calls"] -= 1
                with self.assertRaises(ValueError):
                    p.verify(short)

    def test_observation_mask(self):
        cfg = fixture()
        for label in p.STRATEGIES:
            case = example()
            result = play(case, cfg, label)
            observed = {(k, j) for k, j, _ in result["trace"]}
            self.assertLess(len(observed), 20)
            for fill in (1, p.LIMIT):
                for m in p.METHODS:
                    for j in range(4):
                        if (m, j) not in observed:
                            case["costs"][m][j] = fill
                self.assertEqual(result, play(case, cfg, label))

    def test_malformed_certificates(self):
        for i in range(6):
            proposal = p.witness(example())
            if i == 0:
                proposal["trace"].append(proposal["trace"][0])
            if i == 1:
                proposal["trace"][1][2] = True
            if i == 2:
                proposal["trace"][-1][2] = proposal["optimum"] - 1
            if i == 3:
                proposal["winner"] = "direct"
            if i == 4:
                proposal["trace"][2][1] = False
            if i == 5:
                proposal["calls"] = 7
            with self.assertRaises(ValueError):
                p.verify(proposal)
        bad = example()
        bad["descriptors"]["fold"]["actual"] = 1
        with self.assertRaises(ValueError):
            play(bad, fixture(), "adaptive")

    def test_random_order(self):
        for cuts in itertools.product((1, 2), repeat=4):
            case = example()
            case["costs"]["signed"] = [2] * 4
            for m in p.METHODS[1:]:
                case["costs"][m] = list(cuts)
            total = 0
            for order in itertools.permutations(range(4)):
                review = 4
                upper = 2
                for _ in range(4):
                    for j in order:
                        review += 1
                        if cuts[j] >= upper:
                            break
                    upper = min(upper, max(cuts))
                total += review
            self.assertEqual(p.expectation(case), Fraction(total, 24))

    def test_observation_changes_next_call(self):
        # Sixteen tied pre-layout profiles. The first observed period tells the
        # policy that the initially selected neighbors are the wrong ones.
        desc = {m: {"ideal": 1000, "limits": 0, "spread": [0] * 8} for m in p.METHODS}
        cases = {}
        for i in range(16):
            v = [1300, 1200, 1000, 1000] if i < 8 else [1000, 1000, 1200, 1000]
            costs = {m: [1100] * 4 for m in p.METHODS}
            costs["split"] = v
            cases[f"k{2 * i + 1}x99"] = {"descriptors": desc, "costs": costs}
        model = {"profiles": p.profiles(cases), "fixed": p.fit(cases)}
        case = cases["k31x99"]
        paths = {
            s: [j for m, j, _ in play(case, model, s)["trace"] if m == "split"]
            for s in ("one_shot", "adaptive")
        }
        self.assertEqual(paths, {"one_shot": [0, 1, 2], "adaptive": [0, 2]})

    def test_fit_substitution(self):
        import json
        from pathlib import Path

        book = json.loads(Path(c.BOOK).read_bytes())
        fit = json.loads(Path(c.FIT).read_bytes())
        fit["fixed"]["signed"].reverse()
        with self.assertRaisesRegex(ValueError, "training"):
            c.issue_choices(book, fit, {}, None)

    def test_unobserved_bad_corner(self):
        import json

        q = json.loads(c.previous.paths("base-left")[1].read_bytes())
        healthy = next(iter(q["observations"].values()))
        labels = list(p.CONTEXTS)
        routes = {k: {m: healthy for m in p.METHODS} for k in labels}
        matrix, issues = c.costs_for(routes)
        self.assertFalse(issues)
        row = example()
        row["costs"] = matrix
        chosen = play(row, fixture(), "canonical")
        self.assertEqual(chosen["calls"], 8)
        self.assertTrue(p.authenticate(chosen, matrix))
        self.assertFalse(any(m == "fold" and j == 3 for m, j, _ in chosen["trace"]))
        fake = copy.deepcopy(chosen)
        fake["optimum"] = 2
        for obs in fake["trace"]:
            obs[2] = 2
        self.assertTrue(p.verify(fake))
        with self.assertRaisesRegex(ValueError, "observation"):
            p.authenticate(fake, matrix)
        invalid = copy.deepcopy(healthy)
        invalid["routed"]["views"]["ss"]["limit_violations"] = 1
        routes[labels[3]]["fold"] = invalid
        with self.assertRaisesRegex(ValueError, "inconsistent eligibility"):
            c.costs_for(routes)
        invalid["issues"] = ["ss_electrical"]
        new, errors = c.costs_for(routes)
        self.assertIsNone(new)
        self.assertEqual(errors, {"fold/names-right": ["ss_electrical"]})
        del routes[labels[3]]["fold"]
        self.assertIsNone(c.costs_for(routes)[0])


if __name__ == "__main__":
    unittest.main()
