"""Independent checks of the signed filter records, without synthesis."""

import csv
import unittest
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rows(name):
    with (HERE / name).open(newline="") as f:
        return list(csv.DictReader(f))


def table(name):
    entries = rows(name)
    result = {}
    for r in entries:
        key = (r["task"], r["method"])
        if key in result:
            raise ValueError("duplicate filter and method")
        result[key] = int(r["luts"]), int(r["levels"])
    return result


class TestTransfer(unittest.TestCase):
    def test_ranking(self):
        four, six = table("four.csv"), table("six.csv")
        names = ("infer", "digits", "share")
        picks = rows("picks.csv")
        scores = rows("scores.csv")
        pair_rows = rows("pairs.csv")
        self.assertEqual((len(picks), len(scores), len(pair_rows)), (16, 16, 48))
        self.assertEqual(set(four), set(six))
        self.assertEqual(len(four), 48)
        reversal_counts = {}
        for i, (p, r) in enumerate(zip(picks, scores)):
            t = f"t{i:02d}"
            self.assertEqual((p["task"], r["task"]), (t, t))
            self.assertEqual(p["group"], "reference" if i < 8 else "challenge pool")
            before = [four[t, k] for k in names]
            forecast = [n * d for n, d in before]
            actual = [six[t, k][0] * six[t, k][1] for k in names]
            self.assertEqual(int(r["best"]), min(actual))
            self.assertEqual(
                r["winners"],
                " ".join(k for k, x in zip(names, actual) if x == min(actual)),
            )
            for rule, key in [
                ("conventional", forecast[:2]),
                ("expanded", forecast),
                ("count", before),
                ("depth", [(d, n) for n, d in before]),
            ]:
                winner = key.index(min(key))
                self.assertEqual(p[rule], names[winner])
                self.assertEqual(int(r[rule]), actual[winner] - min(actual))
            self.assertEqual(
                int(r["gain"]), int(r["conventional"]) - int(r["expanded"])
            )
            self.assertEqual(
                int(r["share_vs_best_control"]), actual[2] - min(actual[:2])
            )
            for pos, (j, k) in enumerate(combinations(range(3), 2)):
                q = pair_rows[3 * i + pos]
                self.assertEqual(
                    (q["task"], q["left"], q["right"]), (t, names[j], names[k])
                )
                opposed = (
                    before[j][0] < before[k][0] and before[j][1] > before[k][1]
                ) or (before[j][0] > before[k][0] and before[j][1] < before[k][1])
                group = (
                    "reference" if i < 8 else ("disagreement" if opposed else "other")
                )
                self.assertEqual(q["group"], group)
                if forecast[j] == forecast[k]:
                    result = "predictor tie"
                elif actual[j] == actual[k]:
                    result = "outcome tie"
                elif (forecast[j] < forecast[k]) == (actual[j] < actual[k]):
                    result = "preserved"
                else:
                    result = "reversed"
                self.assertEqual(q["order"], result)
                reversal_counts.setdefault(group, []).append(result == "reversed")
        by_group = {k: Fraction(sum(v), len(v)) for k, v in reversal_counts.items()}
        self.assertEqual(
            by_group,
            {"reference": Fraction(2, 24), "disagreement": Fraction(3, 13), "other": 0},
        )
        gains = [Fraction(100 * int(r["gain"]), int(r["best"])) for r in scores]
        self.assertEqual(sum(gains[:8]) / 8, Fraction(240431, 65436))
        self.assertLess(sum(gains[:8]) - gains[6], 0)
        self.assertLess(sum(gains[8:]), 0)
        self.assertLess(sum(gains), 0)

    def test_preadd(self):
        for p in rows("picks.csv"):
            signs = [
                int("x" + str(i) in p["preadd"])
                * (-1 if "-x" + str(i) in p["preadd"] else 1)
                for i in range(3)
            ]
            remainders = list(map(int, p["remainder"].split()))
            taps = [int(p[k]) for k in "abc"]
            weight = int(p["weight"])
            for x in product(range(-8, 8), repeat=3):
                direct = sum(a * b for a, b in zip(taps, x))
                preadd = sum(s * b for s, b in zip(signs, x))
                other = sum(a * b for a, b in zip(remainders, x))
                self.assertEqual(direct, weight * preadd + other)
                self.assertTrue(-1024 <= direct < 1024)


if __name__ == "__main__":
    unittest.main()
