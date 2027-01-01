"""Exhaustive small examples and proof mutations for one known outage."""

import io
import itertools
import json
import random
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from fractions import Fraction as F
from pathlib import Path
from unittest.mock import patch

from . import access, access_check, cli, extremal, panel, sample
from .adversary import boundary


def direct(p, k, cap):
    """Optimize every surviving subset in every access pool by enumeration."""
    if abs(p.center) > sum(map(abs, p.target)):
        return None
    n = len(p.names)
    size = min(k, cap - 1)
    limits = {
        group: boundary(p.center, p.target, [p.rows[i] for i in group])[0]
        for group in itertools.combinations(range(n), size)
    }
    return max(
        min(
            max(v for group, v in limits.items() if set(group) <= set(pool) - {missing})
            for missing in pool
        )
        for pool in itertools.combinations(range(n), cap)
    )


def check_construction(k, dense):
    p = panel.load(extremal.example(k, dense))
    count = extremal.access_cap(k)
    if len(p.rows) != count or tuple(map(sum, zip(*p.rows, strict=True))) != p.target:
        raise ValueError("target must be the sum of the rows")
    if dense and any(v <= 0 or v.denominator != 1 for r in p.rows for v in r):
        raise ValueError("expected a strictly positive integer matrix")
    found = set()
    checked = 0
    for size in range(k + 1):
        for names in itertools.combinations(p.names, size):
            value, point, weights = extremal.witness(k, names, dense)
            indexes = [p.names.index(key) for key in names]
            ratios = panel.readings(p, point)
            if max((ratios[i] for i in indexes), default=0) != value:
                raise ValueError("out of bounds")
            panel.lower(p, indexes, value, [weights.get(key, 0) for key in names])
            if value:
                if value != F(1, count):
                    raise ValueError("different tolerance")
                found.add(names)
            checked += 1
    if found != set(extremal.winners(k)):
        raise ValueError("working family mismatch")
    return checked


class KnownOutage(unittest.TestCase):
    def test_dense_and_sparse_stress_panels(self):
        for dense in (True, False):
            self.assertEqual(
                [check_construction(k, dense) for k in range(1, 7)],
                [3, 11, 42, 256, 1586, 14893],
            )

    def test_optimizer_recovers_access_bound(self):
        for k in range(1, 5):
            p = panel.load(extremal.example(k))
            n = extremal.access_cap(k)
            for capacity in (n - 1, n):
                doc = access.optimize(p, k, capacity)
                limit = access_check.verify(p, k, capacity, doc)
                self.assertEqual(limit, 0 if capacity < n else F(1, n))
                if limit:
                    self.assertEqual(set(doc["pool"]), set(p.names))
                    for answer in doc["responses"].values():
                        self.assertIn(tuple(answer["selection"]), extremal.winners(k))

    def test_exhaustive_against_direct_oracle(self):
        rng = random.Random(5524)
        for _ in range(140):
            d = rng.randrange(1, 5)
            n = rng.randrange(1, 8)
            doc = {
                "schema": "sv-wire-panel-v1",
                "center_ff": rng.randint(-6, 6),
                "target_ff": [rng.randint(-4, 4) for _ in range(d)],
                "rows_ff": {
                    str(i): [rng.randint(-3, 3) for _ in range(d)] for i in range(n)
                },
                "error_factors": {"0": "3/2"},
            }
            p = panel.load(json.dumps(doc).encode())
            k, cap = rng.randint(0, n), rng.randint(1, n)
            actual = access_check.verify(p, k, cap, access.optimize(p, k, cap))
            self.assertEqual(actual, direct(p, k, cap))

    def test_at_most_budget_after_loss(self):
        # There are three wires. Two accessible sites suffice with one
        # surviving read even though simultaneous read capacity is two.
        p = panel.load(
            b'{"schema":"sv-wire-panel-v1","center_ff":1,"target_ff":[3],"rows_ff":{"a":[1],"b":[1],"c":[1]}}'
        )
        for k in (1, 2, 3):
            r = access.optimize(p, k, 2)
            self.assertEqual(access_check.verify(p, k, 2, r), F(1, 3))
            self.assertEqual(len(r["pool"]), 2)
            self.assertTrue(
                all(len(row["selection"]) == 1 for row in r["responses"].values())
            )

    def test_joint_projection(self):
        from collections import Counter

        names = {"a": {0: 2, 1: -6, 2: 1}, "b": {2: -1}}
        t = Counter({0: 1, 1: -3, 2: 2, 3: 0})
        compressed = sample.compress(1, 1, t, names)
        self.assertEqual(compressed["target_ff"], ["1/250000000", "1/500000000"])
        for v in ((1, 1, 1), (3, 2, -1), (-4, 9, 3)):

            def support(target, a, b, v=v):
                return sum(
                    abs(v[0] * x + v[1] * y + v[2] * z)
                    for x, y, z in zip(target, a, b, strict=True)
                )

            p = panel.load(json.dumps(compressed).encode())
            actual = support(p.target, *p.rows) * 10**9
            self.assertEqual(
                actual, support(list(t.values()), [2, -6, 1, 0], [0, 0, -1, 0])
            )
        routed = panel.load(sample.reserve_example())
        self.assertEqual((routed.names, len(routed.target)), (tuple(sample.FIVE), 189))

    def test_full_tree_with_unequal_access(self):
        from . import replay

        p = panel.load(sample.reserve_example())
        archived = replay.HERE / "availability.json"
        ref = json.loads(archived.read_text())["neural108"]
        self.assertEqual(tuple(ref["pool"]), p.names)
        for cap in (4, 5):
            proof = access.optimize(p, 3, cap)
            achieved = access_check.verify(p, 3, cap, proof)
            self.assertEqual(
                replay.fixed(achieved),
                ref["worst_ff"] if cap == 5 else "0.000000000000",
            )
            self.assertEqual(bool(achieved), cap == 5)
            if achieved:
                self.assertTrue(
                    all(v not in a["selection"] for v, a in proof["responses"].items())
                )
                self.assertGreater(achieved, F("0.017256698464"))
                self.assertLess(achieved, F("0.017256698465"))

    def test_mutations_and_cross_budget_confusion(self):
        p = panel.load(extremal.example(3))
        proof = access.optimize(p, 3, 6)
        name = proof["pool"][0]
        self.assertEqual(access_check.verify(p, 3, 6, proof), F(1, 6))
        for key, value in [
            ("capacity", 5),
            ("pool", proof["pool"][:-1]),
            ("limit_ff", None),
            ("budget", 2),
            ("responses", {}),
            ("zero_points", []),
            ("approved", True),
            ("measurements", False),
            ("schema", "sv-wire-proof-v1"),
            ("limit_ff", "1/5"),
            ("limit_ff", "1/7"),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                access_check.verify(p, 3, 6, proof | {key: value})
        for key, value in [
            ("selection", [name]),
            ("bound_ff", "1/8"),
            ("multipliers", ["0"] * 3),
        ]:
            bad = deepcopy(proof)
            bad["responses"][name][key] = value
            with self.assertRaises(ValueError):
                access_check.verify(p, 3, 6, bad)
        with self.assertRaises(ValueError):
            panel.verify(p, 3, proof)

    def test_cli_replays_saved_proof_without_search(self):
        def run(*args):
            s = io.StringIO()
            with redirect_stdout(s), redirect_stderr(io.StringIO()):
                cli.main(args)
            return s.getvalue()

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            data = folder / "input.json"
            proof = folder / "proof.json"
            data.write_text(run("--stress-panel", "2"))
            base = ("--panel", str(data))
            proof.write_text(
                run(
                    *base,
                    "--budget",
                    "2",
                    "--access",
                    "4",
                    "--error-ff",
                    ".249",
                    "--json",
                )
            )
            again = (*base, "--check", str(proof))
            with patch.object(
                access, "optimize", side_effect=AssertionError("unexpected search")
            ):
                self.assertIn("tolerates any one loss", run(*again))
                self.assertIn(
                    "every access plan admits zero", run(*again, "--error-ff", "0.25")
                )
                with self.assertRaises(SystemExit):
                    run(*again, "--access", "3")
            for bad in [
                ("--access", "3"),
                ("--example-panel", "--access", "3"),
                ("--stress-panel", "0"),
            ]:
                with self.assertRaises(SystemExit):
                    run(*bad)
            self.assertEqual(run("--example-access").encode(), sample.reserve_example())


if __name__ == "__main__":
    unittest.main()
