"""Independent checks for the cost of protecting specified comparisons."""

import json
import random
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from itertools import combinations
from pathlib import Path
from zipfile import ZipFile

from .. import records, sheets
from . import certificate as proof
from . import cohort as engine
from . import reserve as r
from . import study


def cohort(kind, menu, keep, seq):
    return r.Panel(
        {kind: (seq, 1)}, {kind: tuple(map(str, range(len(seq))))}, menu, keep, keep, {}
    )


def exhaustive(options, row, fixed, w):
    for n in range(len(fixed), len(options) + 1):
        for xs in combinations(options, n):
            if set(fixed) - set(xs):
                continue
            if all(
                any(a <= lo < hi <= b and hi - lo > w for lo, hi in combinations(xs, 2))
                for a, b in row
            ):
                return n
    return None


def menu_value(menu):
    return {
        "first": menu.first,
        "last": menu.last,
        "step": menu.step,
        "menu": list(menu.values),
    }


class Named(unittest.TestCase):
    def test_an_obstruction_cannot_replace_a_promised_case(self):
        with ZipFile(study.APP) as z:
            raw = z.read("clockplan/adder.csv")
        files = sheets.files(raw, records.Protocol(records.Grid(), reversal=True), 2)
        data = r.panel(files)
        original = sorted(r.survives(data.jobs, data.original))
        self.assertEqual(original, ["c0-k05-q00000000", "c0-k05-q00000020"])
        for request, width, expected in (
            ("eligible", 0, 38),
            ("original", 2999, 4),
            ("original", 3000, None),
            ("eligible", 50000, None),
        ):
            roster = sorted(data.jobs) if request == "eligible" else original
            cert = engine.nominate(data, roster, width)
            self.assertEqual(proof.verify(files, cert, request, width), expected)
            if expected is None:
                self.assertNotIn("requests_fs", cert)
                self.assertEqual(
                    len(cert["blocked_windows"]), 2 if width == 3000 else 15
                )
            changed = deepcopy(cert)
            changed["source"]["model_fs"] = "0"
            with self.assertRaisesRegex(ValueError, "different plan"):
                proof.verify(files, changed, request, width)
            with self.assertRaisesRegex(ValueError, "different or unavailable"):
                proof.verify(files, cert, roster[1:], width)
            with self.assertRaisesRegex(ValueError, "loss policy"):
                proof.verify(files, cert, request, width + 1)

    def test_branch_and_invalid_lower_bound(self):
        points = (1, 3, 4, 5, 7, 8, 11, 12, 13, 15, 16, 17, 19)
        grid = r.Menu(1, 19, 1, points)
        row = ((1, 7), (3, 12), (5, 15), (5, 19), (8, 13))
        data = cohort("repeat", grid, (), row)
        cert = engine.nominate(data, ["repeat"], 4)
        self.assertEqual(cert["minimum"], 5)
        self.assertEqual(exhaustive(points, row, (), 4), 5)
        self.assertIsNotNone(cert["proof"])
        ceiling, _ = proof.menu_of(menu_value(grid))
        groups = {("repeat", str(j)): pair for j, pair in enumerate(row)}
        proof.audit_bound(groups, 4, ceiling, (), 5, cert["proof"])
        with self.assertRaisesRegex(ValueError, "unproved"):
            proof.audit_bound(groups, 4, ceiling, (), 5, None)
        with self.assertRaisesRegex(ValueError, "split"):
            proof.audit_bound(
                groups, 4, ceiling, (), 5, ["repeat", "1", "12", None, None]
            )
        with self.assertRaisesRegex(ValueError, "search limit"):
            engine.nominate(data, ["repeat"], 4, limit=1)

    def test_no_silent_relaxation(self):
        data = cohort("x", r.Menu(1, 10, 1), (2, 3), ((1, 7), (3, 10)))
        for names in (["x", "x"], [], ["y"], ["x", "y"]):
            with self.assertRaises(ValueError):
                engine.nominate(data, names, 2)
        locked = engine.nominate(data, ["x"], 2)
        free = engine.nominate(data, ["x"], 2, True)
        self.assertIn("2", locked["requests_fs"])
        self.assertIn("3", locked["requests_fs"])
        self.assertLessEqual(free["minimum"], locked["minimum"])

    def test_freezing_and_standalone_verifier(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            def call(exe, args, expected=0):
                isolated = exe.name != "cohort.py"
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-IB" if isolated else "-B",
                        str(exe),
                        *args.split(),
                    ],
                    cwd=tmp,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=240,
                )
                self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)

            # The starter has a singleton, so even the zero-width loss matters.
            call(study.APP, "--demo starter --budget 2 --out source")
            call(
                Path(engine.__file__),
                "source --original --band-ps 0 --out impossible.json",
            )
            verifier = base / "checker.py"
            with verifier.open("xb") as stream:
                stream.write(Path(proof.__file__).read_bytes())
            call(verifier, "source impossible.json --original --band-ps 0")
            args = "source --case stride --band-ps 0 --out witness.json"
            call(Path(engine.__file__), args)
            call(Path(engine.__file__), args, 2)
            call(verifier, "source witness.json --case stride --band-ps 0")
            call(verifier, "source witness.json --case edge --band-ps 0", 2)
            call(verifier, "source witness.json --case stride --band-ps 0 --release", 2)
            witness = json.loads((base / "witness.json").read_bytes())
            self.assertTrue(witness["possible"])
            witness["observations_fs"]["stride"]["A"][1] = witness["observations_fs"][
                "stride"
            ]["A"][0]
            (base / "forged.json").write_bytes(r.packed(witness))
            call(verifier, "source forged.json --case stride --band-ps 0", 2)
            call(
                Path(engine.__file__),
                "source --original --band-ps 1 --out source/extra.json",
                2,
            )
            self.assertFalse((base / "source/extra.json").exists())

    def test_neighbors_include_the_first_excluded_width(self):
        from . import named

        files, data, roster = named.reference()
        cases = json.loads(named.TARGET.read_bytes())
        for budget, last, reason in (
            (23, None, 24),
            (24, 30999, 25),
            (25, 40999, 26),
            (26, 59999, None),
        ):
            known = cases[str(budget)]
            cert = engine.tolerance(data, roster, budget)
            self.assertEqual(known, cert)
            self.assertEqual(proof.verify_tolerance(files, cert, roster, budget), last)
            self.assertEqual(cert["first_failure"].get("minimum"), reason)
            with self.assertRaises(ValueError):
                proof.verify_tolerance(files, cert, roster[:-1], budget)
            with self.assertRaises(ValueError):
                proof.verify_tolerance(files, cert, roster, budget + 1)
            changed = deepcopy(cert)
            changed["last_fs"] = "0" if last is None else str(last + 1)
            with self.assertRaises((ValueError, TypeError)):
                proof.verify_tolerance(files, changed, roster, budget)
            if last is not None:
                changed = deepcopy(cert)
                changed["first_failure"] = cert["feasible"]
                with self.assertRaises(ValueError):
                    proof.verify_tolerance(files, changed, roster, budget)
        self.assertEqual(
            cases["26"]["first_failure"]["blocked_windows"],
            [
                {
                    "case": "c1-k23-q00800000",
                    "clock": "direct-first",
                    "lo_fs": "49904000",
                    "hi_fs": "49964000",
                }
            ],
        )

    def test_threshold_with_locks_and_irregular_menus(self):
        rng = random.Random(951764)
        for i in range(100):
            points = tuple(sorted(rng.sample(range(1, 31), rng.randint(3, 8))))
            menu = r.Menu(points[0], points[-1], 1, points)
            row = tuple(
                tuple(sorted(rng.sample(points, 2))) for _ in range(rng.randint(1, 4))
            )
            keep = tuple(sorted(rng.sample(points, rng.randrange(3))))
            data = cohort("named", menu, keep, row)
            budget = rng.randrange(7)
            for release in (False, True):
                best = None
                for xs in combinations(points, min(len(points), budget)):
                    if (not release and set(keep) - set(xs)) or not xs:
                        continue
                    groups = [[x for x in xs if a <= x <= b] for a, b in row]
                    if all(len(v) >= 2 for v in groups):
                        limit = min(max(v) - min(v) - 1 for v in groups)
                        best = max(best if best is not None else -1, limit)
                result = engine.tolerance(data, ["named"], budget, release)
                self.assertEqual(
                    result["last_fs"], None if best is None else str(best), i
                )

    def test_two_thousand_small_menus(self):
        rng = random.Random(320506)
        totals = [0, 0]
        for i in range(2000):
            n = rng.randint(2, 10)
            opts = (
                tuple(sorted(rng.sample(range(1, 23), n)))
                if i % 2
                else tuple(range(2, n * 2 + 1, 2))
            )
            grid = (
                r.Menu(opts[0], opts[-1], 1, opts)
                if i % 2
                else r.Menu(opts[0], opts[-1], 2)
            )
            keep = tuple(sorted(rng.sample(opts, rng.randint(0, min(3, n)))))
            span = rng.randrange(7)
            jobs = {
                str(t): (
                    tuple(
                        tuple(sorted(rng.sample(opts, 2)))
                        for _ in range(rng.randint(1, 3))
                    ),
                    1,
                )
                for t in range(rng.randint(1, 5))
            }
            labels = {key: tuple("abc"[: len(row)]) for key, (row, _) in jobs.items()}
            data = r.Panel(jobs, labels, grid, keep, keep, {})
            cert = engine.nominate(data, list(jobs), span)
            wanted = {
                (k, g): jobs[k][0][j]
                for k, gs in labels.items()
                for j, g in enumerate(gs)
            }
            gold = exhaustive(opts, wanted.values(), keep, span)
            self.assertEqual(cert.get("minimum"), gold, i)
            totals[int(gold is not None)] += 1
            if gold is None:
                self.assertTrue(any(b - a <= span for a, b in wanted.values()))
                continue
            xs = tuple(map(int, cert["requests_fs"]))
            self.assertEqual(len(set(xs)), gold)
            self.assertTrue(set(keep) <= set(xs) <= set(opts))
            for a, b in wanted.values():
                self.assertTrue(
                    any(
                        a <= l < h <= b and h - l > span for l, h in combinations(xs, 2)
                    )
                )
            ceiling, _ = proof.menu_of(menu_value(grid))
            proof.audit_bound(wanted, span, ceiling, keep, gold, cert["proof"])
            with self.assertRaises(ValueError):
                proof.audit_bound(wanted, span, ceiling, keep, gold + 1, cert["proof"])
        self.assertEqual(totals, [1218, 782])


if __name__ == "__main__":
    unittest.main()
