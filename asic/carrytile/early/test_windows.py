"""Independent finite-window checks for a maximum distance between two requests."""

import json
import random
import unittest
from itertools import product

from bench.carrytile.orders import guards

from . import forecast as f
from . import records, score, windows


def independent(group, tolerance):
    """Every hit pair can be tightened until its first or second clock hits an edge.

    Fix one maximum hit set. Intersect lower and upper bounds per axis. If
    they are disjoint, closest points are an upper and a lower bound. For
    overlap a single largest lower bound works on both axes. Only these
    pairs need be considered; any extra hits have positive weight.
    """
    edges = [set(), set()]
    weights = {}

    def pass_bound(arm, request):
        low = request * 1000 - tolerance
        high = request * 1000 + tolerance
        return (
            low >= arm.control + 25_000
            and low >= arm.fast + 25_000
            and all(low >= x + 25_000 for x in arm.peaks)
            and high < arm.slow - 25_000
        )

    for i, item in enumerate(group):
        weights[item.mass] = weights.get(item.mass, 0) | (1 << i)
        for k, a in enumerate(item.pair):
            for p in (a.control, a.fast, *a.peaks):
                x, r = divmod(p + 25_000 + tolerance, 1000)
                edges[k].add(x + bool(r))
            x, r = divmod(a.slow - 25_000 - tolerance, 1000)
            edges[k].add(x - int(not r))
    shared = edges[0] | edges[1]
    mask = [
        {
            t: sum(
                1 << j for j, item in enumerate(group) if pass_bound(item.pair[lane], t)
            )
            for t in shared
        }
        for lane in (0, 1)
    ]
    top = {}
    for x in shared:
        if not mask[0][x]:
            continue
        for y in shared:
            if x != y and (x not in edges[0] or y not in edges[1]):
                continue
            subset = mask[0][x] & mask[1][y]
            if subset:
                n = sum(w * (subset & b).bit_count() for w, b in weights.items())
                top[abs(x - y)] = max(n, top.get(abs(x - y), 0))
    out = []
    for dist, n in sorted(top.items()):
        if not out or n > out[-1][1]:
            out.append((dist, n))
    return out


class Search(unittest.TestCase):
    def test_exhaustive(self):
        rng = random.Random(104)

        def arm():
            low = rng.randint(99_000, 105_999)
            high = rng.randint(197_000, 209_999)
            return guards.Limits(
                low,
                high,
                98_991,
                (89_250, 89_350),
                (rng.randint(96_000, 102_000), 90_000),
                (),
            )

        for _ in range(100):
            sample = [
                guards.Test((arm(), arm()), rng.randint(1, 8), {"k": 2, "c": 0})
                for _ in range(6)
            ]
            brute = {}
            for x, y in product(range(149, 160), repeat=2):
                hits = sum(
                    v.mass
                    for v in sample
                    if all(
                        1000 * t >= max(a.fast, a.control, *a.peaks) + 50_000
                        and 1000 * t + 50_000 < a.slow
                        for t, a in zip((x, y), v.pair, strict=True)
                    )
                )
                brute[abs(x - y)] = max(brute.get(abs(x - y), 0), hits)
            answer = []
            for dist, n in sorted(brute.items()):
                if n > (answer[-1][1] if answer else 0):
                    answer.append((dist, n))
            self.assertEqual(independent(sample, 25000), answer)
            self.assertEqual(
                [
                    (x["separation_ps"], x["mass"])
                    for x in windows.by_window(sample, 25000)
                ],
                answer,
            )

    def test_all_direct_layouts(self):
        values = records.read()
        outcome = json.loads((records.HERE / windows.FILE).read_bytes())
        self.assertEqual(outcome["measurements"], 0)
        self.assertIs(outcome["prospective"], False)
        for depth, t in product(f.DEPTHS, f.CORNERS):
            pair = [values[order + f"-b{depth}", t] for order in f.ORDERS]
            group, _, _ = score.population(pair, t)
            stored = outcome["panels"][f"{depth}/{t}"]
            for tolerance in windows.TOLERANCES:
                actual = [
                    (x["separation_ps"], x["mass"])
                    for x in stored["curves"][str(tolerance)]
                ]
                self.assertEqual(actual, independent(group, tolerance))

    def test_empty_and_open(self):
        self.assertEqual(independent([], 25000), [])
        a = guards.Limits(100000, 200000, 90000, (90000, 90000), (90000, 90000), ())
        self.assertEqual(windows.bounds(a, 25000), (150, 149))
        self.assertEqual(windows.bounds(a._replace(slow=200001), 25000), (150, 150))


if __name__ == "__main__":
    unittest.main()
