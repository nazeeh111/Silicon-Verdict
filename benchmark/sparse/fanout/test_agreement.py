"""Recompute from slack paths by subset optimization, without a cycle algorithm."""

import csv
import json
import unittest
import zlib
from functools import lru_cache
from itertools import permutations
from pathlib import Path

from . import agreement

ROOT = Path(__file__).resolve().parents[1]


def panel_data():
    with (ROOT / "records/predictions.json").open() as f:
        pred = json.load(f)
    original = {}
    revised = {}
    for p in range(4):
        for path, target in (
            (ROOT / "records/layout" / f"route{p}.json.z", original),
            (ROOT / "fanout/records" / ("fanout-" + "abcd"[p] + ".json.z"), revised),
        ):
            group = json.loads(zlib.decompress(path.read_bytes()))["results"]
            target.update(group)

    def period(row, corner, pin):
        setup = row["sides"][pin]["views"][corner]["setup"]
        return max(20_000_000 - r[0] for r in setup)

    values = {}
    for k, r in revised.items():
        old = original[k]
        paired = not any(leaf["issues"] for leaf in old["net_audit"].values())
        prev = max(period(old, "tt", s) for s in ("left", "right")) if paired else None
        ideal = max(20_000_000 - v[0] for v in pred["screen"][k]["ideal"]["setup"])
        six = [period(r, c, s) for c in ("tt", "ss", "ff") for s in ("left", "right")]
        common = [max(six[i : i + 2]) for i in (0, 2, 4)]
        values[k] = {
            "trees": [prev, common[0]],
            "mapping": [ideal, common[0]],
            "pins": six[:2],
            "libraries": common,
            "six": six,
        }
    return pred, values


def best_order(costs):
    """Append each possible last job. Pay the worst earlier excess over it."""

    @lru_cache(None)
    def dp(options):
        if len(options) <= 1:
            return 0
        candidates = []
        for last in options:
            prefix = options - {last}
            worst = max(
                x - y
                for job in prefix
                for x, y in zip(costs[job], costs[last], strict=True)
            )
            candidates.append(max(dp(prefix), worst))
        return min(candidates)

    return dp(frozenset(costs))


def excess(scores):
    optimum = list(map(min, zip(*scores.values(), strict=True)))
    return {
        k: max(t - best for t, best in zip(v, optimum, strict=True))
        for k, v in scores.items()
    }


class Order(unittest.TestCase):
    def test_cyclic_data(self):
        # With half-unit errors every pair permits a common order in isolation.
        # A<B<C<A is still forced. A full unit per estimate is necessary.
        scores = {"a": [10, 11, 12], "b": [12, 10, 11], "c": [11, 12, 10]}
        for names in permutations(scores):
            r = agreement.solve({k: scores[k] for k in names}, "a")
            self.assertEqual(
                (r["pair_2r_fs"], r["order_2r_fs"], len(r["cycle"])), (1, 2, 3)
            )
            self.assertEqual(best_order(scores), 2)

    def test_boundary(self):
        r = agreement.solve({"a": [10, 13], "b": [11, 12]}, "b")
        self.assertEqual(r["winner_2r_fs"], 1)
        self.assertEqual(r["order_2r_fs"], 1)
        self.assertIn([25, 25], r["fit_2fs"])
        self.assertEqual(agreement.solve({"a": [2], "b": [2]}, "b")["cycle"], [])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            agreement.solve({"a": [1, None]}, "a")

    def test_order_ledger(self):
        pred, timings = panel_data()
        seen = set()
        with agreement.TABLE.open(newline="") as f:
            results = list(csv.DictReader(f))
        self.assertEqual(len(results), 320)
        for row in results:
            key = row["run"], row["task"], row["panel"]
            self.assertNotIn(key, seen)
            seen.add(key)
            menu = pred["cohorts"][key[0]][key[1]]["available"]
            controls = {"direct", "majority", "generate", "split"}
            limited = {k: v for k, v in menu.items() if k in controls | {"sparse"}}

            def pick(options, unit, controls=controls):
                def rank(label):
                    info = pred["screen"][options[label]]
                    score = (
                        info["logic"]["ticks"] if unit else info["ideal"]["period_fs"]
                    )
                    return (score, label not in controls, label)

                return options[min(options, key=rank)]

            self.assertEqual(
                [row[k] for k in ("pick", "unit_pick", "sparse_pick")],
                [pick(menu, False), pick(menu, True), pick(limited, False)],
            )
            a = {k: timings[k][key[2]] for k in menu.values()}
            missing = sum(v is None for line in a.values() for v in line)
            self.assertEqual(int(row["missing"]), missing)
            self.assertEqual(int(row["sources"]), len(a))
            if missing:
                self.assertEqual(key[2], "trees")
                self.assertTrue(key[1].startswith("p3"))
                self.assertTrue(all(row[k] == "" for k in row if k.endswith("_fs")))
                continue
            losses = excess(a)
            own = excess({k: a[k] for k in limited.values()})
            expect = {
                "order": best_order(a),
                "winner": min(losses.values()),
                "choice": losses[row["pick"]],
                "unit": losses[row["unit_pick"]],
                "sparse": losses[row["sparse_pick"]],
                "limited_choice": own[row["sparse_pick"]],
                "limited_winner": min(own.values()),
            }
            for k, v in expect.items():
                self.assertEqual(v, int(row[k + "_2r_fs"]), str(key))
            order = row["ranking"].split()
            self.assertCountEqual(order, a.keys())
            self.assertEqual(losses[order[0]], expect["winner"])
            for sequence in zip(*(a[k] for k in order), strict=True):
                for i, t in enumerate(sequence):
                    self.assertLessEqual(max(sequence[: i + 1]) - t, expect["order"])
        self.assertEqual(len(seen), len(results))


if __name__ == "__main__":
    unittest.main()
