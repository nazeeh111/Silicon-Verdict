"""Second calculation from the ten reported slacks and exact saved slopes."""

import csv
import hashlib
import json
import unittest
import zlib
from fractions import Fraction as Q
from itertools import combinations
from math import lcm

from . import evidence as E
from . import forecast as saved
from . import frame as F
from . import policy as P

ORDER = [
    "direct",
    "balanced",
    "folded",
    "digits",
    "csa",
    "majority",
    "coupled",
    "weave",
    "contract",
    "sparse",
    "dense",
    "shift",
]


def features(record):
    taps = [20000000 - x[0] for x in record["ideal"]["setup"]]
    assert len(taps) == 10
    shape = record["logic"]
    return [
        max(taps) * 1000,
        100 * sum(taps),
        1000 * (max(taps) - min(taps)),
        min(x[0] for x in record["ideal"]["hold"]) * 1000,
        int(Q(record["area_um2"]) * 1000000),
        shape["gates"] * 10000000,
        shape["depth"] * 100000000,
        max(map(int, shape["counts"])) * 100000000,
    ]


def coefficients(table):
    weights = [[Q(w) for w in row] for row in table]
    unit = lcm(*(v.denominator for r in weights for v in r))
    return unit, [[int(v * unit) for v in col] for col in zip(*weights, strict=True)]


def matrix(inputs, model):
    unit, cols = model
    scores = {
        j: [
            unit * x[0] + sum(u * v for u, v in zip(x, col, strict=True))
            for col in cols
        ]
        for j, x in inputs.items()
    }
    costs = {
        k: max(
            a - b for other in scores.values() for a, b in zip(row, other, strict=True)
        )
        for k, row in scores.items()
    }
    return costs, scores


class Decisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lock = saved.check()
        fit = json.loads(saved.FIT.read_bytes())
        cls.models = {k: coefficients(m) for k, m in fit["beta"].items()}
        with saved.TABLE.open(newline="") as src:
            table = list(csv.DictReader(src))
            cls.table = {r["task"]: r for r in table}
        cls.maps = {}
        for phase in F.MAPS:
            doc = json.loads(
                zlib.decompress((E.DEST / (phase + ".json.z")).read_bytes())
            )
            cls.maps.update(doc["results"])
        if len(table) != len(cls.table) or len(cls.table) != 64:
            raise ValueError("one row per task")

    def test_all_decisions(self):
        self.assertEqual(len(self.maps), 640)
        self.assertEqual(len(self.lock["tasks"]), 64)
        for name, task in self.lock["tasks"].items():
            row = self.table[name]
            labels = task["aliases"]
            js = list(dict.fromkeys(labels[k] for k in ORDER))
            self.assertEqual(js, task["jobs"])
            vectors = {k: features(self.maps[k]) for k in js}
            mapped = {k: x[0] for k, x in vectors.items()}
            scores = {
                "mapped": mapped,
                "direct": {labels["direct"]: 0},
                "unit": {k: x[7] for k, x in vectors.items()},
                "area": {k: x[4] for k, x in vectors.items()},
                "controls": {labels[j]: mapped[labels[j]] for j in ORDER[:6]},
                "plus_sparse": {
                    labels[j]: mapped[labels[j]] for j in ORDER[:6] + ["sparse"]
                },
            }
            for mode, (unit, cols) in self.models.items():
                losses, estimate = matrix(vectors, (unit, cols))
                scores[mode] = losses
                base = estimate[labels["direct"]]
                shown = {
                    j: [
                        round(Q(x - y, unit * 1000))
                        for x, y in zip(a, base, strict=True)
                    ]
                    for j, a in estimate.items()
                }
                self.assertEqual(shown, task["differences_from_direct_fs"][mode])
                if mode == "updated":
                    scores["conservative"] = {
                        j: max(
                            losses[j], max(unit * (mapped[j] - mapped[k]) for k in js)
                        )
                        for j in js
                    }
            self.assertEqual(set(scores), set(P.RULES))
            for rule, values in scores.items():
                tied = [
                    j for j in js if j in values and values[j] == min(values.values())
                ]
                self.assertEqual(task["votes"][rule], {"chosen": tied[0], "ties": tied})
                self.assertEqual(row[rule], tied[0].split("-", 1)[1])

    def test_disagreement_search(self):
        for i, v in F.TASKS:
            name = F.task(i, v)
            task = self.lock["tasks"][name]

            def lottery(pair, i=i, v=v):
                return hashlib.sha256(f"{i}|{v}|{pair[0]}|{pair[1]}".encode()).digest()

            keys = sorted(j.split("-", 1)[1] for j in task["jobs"])
            pairs = sorted(combinations(keys, 2), key=lottery)
            valid = []
            for pair in pairs[3:]:
                first, second = [self.maps[name + "-" + j] for j in pair]
                small, large = [j["logic"]["ticks"] for j in (first, second)]
                x, y = [j["ideal"]["period_fs"] for j in (first, second)]
                if (small - large) * (x - y) < 0:
                    num, den = small * y, large * x
                    valid.append((Q(min(num, den), max(num, den)), lottery(pair), pair))
            expected = {
                "reference": list(map(list, pairs[:3])),
                "stress": [list(p) for _, _, p in sorted(valid)[:3]],
                "eligible": len(valid),
                "pairs": len(pairs),
            }
            self.assertEqual(expected, task["samples"])

    def test_bad_record(self):
        doc = E.read(F.MAPS[0])
        with self.assertRaises(ValueError):
            E.validate(F.MAPS[1], doc)
        label = next(iter(doc["results"]))
        original = doc["results"][label]["domain"]["rtl"]["words"]
        doc["results"][label]["domain"]["rtl"]["words"] = original - 1
        with self.assertRaisesRegex(ValueError, "partial proof"):
            E.validate(F.MAPS[0], doc)
        doc["results"].pop(label)
        with self.assertRaisesRegex(ValueError, "lost circuit"):
            E.validate(F.MAPS[0], doc)


if __name__ == "__main__":
    unittest.main()
