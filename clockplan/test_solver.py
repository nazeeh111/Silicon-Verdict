"""Independent enumeration, hostile inputs and real CLI round trips."""

import csv
import dataclasses
import io
import itertools
import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from . import audit, sheets, solve
from .records import Grid, Protocol, fs, parse, predict, ps

HERE = Path(__file__).resolve().parent
RAW = (HERE / "starter.csv").read_bytes()


def panel(source, p):
    return [predict(row, p) for row in parse(source)]


def direct(cases, settings, tolerance):
    points = set(settings)
    return sum(
        w
        for seq, w in cases.values()
        if all(any(a + tolerance <= v <= b - tolerance for v in points) for a, b in seq)
    )


class Exact(unittest.TestCase):
    def test_complete_search(self):
        rng = random.Random(302450)
        choices = range(9)
        menus = [
            tuple(m for k in range(n + 1) for m in itertools.combinations(choices, k))
            for n in range(5)
        ]
        for i in range(900):
            cases = {
                j: (
                    tuple(
                        tuple(sorted((rng.randrange(9), rng.randrange(9))))
                        for _ in range(rng.randint(1, 4))
                    ),
                    rng.randint(1, 5) * (1 << 75 if i % 3 == 0 else 1),
                )
                for j in range(rng.randint(1, 9))
            }
            k = rng.randint(0, 4)
            value, points = solve.solve(cases, k)
            expected = max((direct(cases, x, 0), -len(x)) for x in menus[k])
            self.assertEqual((value, -len(points)), expected, i)
            self.assertEqual(value, direct(cases, points, 0), i)
            self.assertTrue(audit.possible(cases, k, value))
            self.assertFalse(audit.possible(cases, k, value + 1))
            if value:
                self.assertFalse(audit.possible(cases, len(points) - 1, value))

    def test_irregular_grids_and_strict_rounding(self):
        for grid, points in [
            (Grid(3, 21, 5), (3, 8, 13, 18)),
            (Grid.explicit([3, 12, 15, 21]), (3, 12, 15, 21)),
        ]:
            p = Protocol(grid, 0, 0)
            from .records import Bound

            for lo, hi in itertools.product(range(-6, 29), repeat=2):
                usable = [t for t in points if lo <= t <= hi]
                expected = (usable[0], usable[-1]) if usable else None
                self.assertEqual(grid.clip(lo, hi), expected)
                self.assertEqual(audit.allowed(grid, lo, hi), expected)
                b = Bound("X", lo, hi, "ref", "slow")
                nearest, margin = solve.nearest(b, grid)
                best = max(min(t - lo, hi - t) for t in points)
                self.assertEqual(
                    (min(nearest - lo, hi - nearest), margin), (best, best)
                )
                self.assertEqual(sheets.diagnose(b, p)[0], expected or (None, None))
        for bad in ("x", "nan", "1.0000", "-0.00001", "1e03", "", True, "+10", " 2"):
            with self.assertRaises(ValueError):
                fs(bad)
        for v in (-1000001, -1, 0, 1010, 77823, 10**20 + 579):
            self.assertEqual(fs(ps(v)), v)
        for vals in ([], [1, 0], [1, 1], [False, 2], [1.0]):
            with self.assertRaises(ValueError):
                Grid.explicit(vals)

    def test_robustness_and_forged_witnesses(self):
        p = Protocol(Grid())
        candidates = panel(RAW, p)
        result = solve.optimize(candidates, p)
        self.assertEqual(result.points, (850000, 969000, 974000))
        self.assertEqual(result.tolerance, 25000)
        self.assertEqual(result.next_value, 1)
        self.assertEqual(
            set(audit.check(candidates, p, None, result)), {"stride", "edge"}
        )
        for change in (
            {"points": (849001, 969000, 974000)},
            {"value": 3},
            {"tolerance": 25001},
            {"next_value": 2},
            {"minimum": result.minimum[:-1]},
            {"points": result.points[::-1]},
        ):
            with self.assertRaises(ValueError):
                audit.check(candidates, p, None, dataclasses.replace(result, **change))
        for forged in [
            dataclasses.replace(candidates[0], winners=()),
            dataclasses.replace(candidates[0], bounds=()),
        ]:
            with self.assertRaises(ValueError):
                audit.check([forged, *candidates[1:]], p, None, result)
        blocked = solve.optimize(candidates, p, 0)
        self.assertEqual(blocked.points, ())
        self.assertEqual(audit.check(candidates, p, 0, blocked), {})
        with self.assertRaises(ValueError):
            solve.optimize(candidates, p, -1)

    def test_full_schedule_and_counterexample(self):
        # Three points earn two, four earn two and five earn three.
        three = {
            0: (((1, 1), (2, 2), (3, 3)), 1),
            1: (((1, 1), (2, 2), (3, 3)), 1),
            2: (((1, 1), (4, 4), (5, 5)), 1),
        }
        self.assertEqual(
            [solve.solve(three, k)[0] for k in range(6)], [0, 0, 0, 2, 2, 3]
        )

    def test_irregular_menu_survival(self):
        rng = random.Random(175)
        for _ in range(80):
            values = sorted(rng.sample(range(1, 26), 6))
            p = Protocol(Grid.explicit(values), 0, rng.randrange(4))
            budget = rng.randrange(5)
            raw = io.StringIO(newline="")
            writer = csv.writer(raw, lineterminator="\n")
            writer.writerow(
                [
                    "case",
                    "run",
                    "lane",
                    "method",
                    "setup_ps",
                    "bit",
                    "held",
                    "before",
                    "after",
                    "weight",
                    "hold_ps",
                ]
            )
            jobs = {}
            for i in range(5):
                seq = []
                w = rng.randrange(1, 11)
                for label in ("east", "north"):
                    lo, hi = sorted(rng.sample(range(1, 28), 2))
                    seq.append((lo, hi - 1))
                    for slot, time in [("X", lo), ("Y", hi), ("control", 1)]:
                        words = (0, 0, 2, 3) if slot != "control" else ("",) * 4
                        writer.writerow((i, label, slot, slot, ps(time), *words, w, 0))
                jobs[i] = seq, w
            candidates = panel(raw.getvalue().encode(), p)
            result = solve.optimize(candidates, p, budget)
            audit.check(candidates, p, budget, result)
            options = [
                x for k in range(budget + 1) for x in itertools.combinations(values, k)
            ]
            best, n = max((direct(jobs, s, p.delivery), -len(s)) for s in options)
            self.assertEqual((result.value, -len(result.points)), (best, n))
            if not best:
                continue
            bound = max(
                e
                for e in range(p.delivery, 30)
                if any(len(s) == -n and direct(jobs, s, e) == best for s in options)
            )
            self.assertEqual(result.tolerance, bound)
            self.assertEqual(
                result.next_value,
                max(direct(jobs, s, bound + 1) for s in options if len(s) == -n),
            )


class Inputs(unittest.TestCase):
    def test_case_coverage(self):
        p = Protocol(Grid(), reversal=True)
        s, rows, pins = sheets.generate(RAW, p)
        self.assertFalse(s["physical"])
        self.assertFalse(s["approved"])
        self.assertEqual(s["measurements"], 0)
        self.assertEqual(s["decision"], "HOLD")
        self.assertEqual(s["total_weight"], 4)
        self.assertEqual(s["covered_cases"], 2)
        self.assertEqual(len(pins), 12)
        self.assertEqual(len(rows), 8)
        self.assertEqual(s["fraction"], "1/2")
        self.assertEqual({r[0] for r in pins}, {"edge", "stride"})
        self.assertEqual(min(fs(r[-1]) for r in pins), 0)
        self.assertEqual(
            [r[8:10] for r in rows if r[0] == "edge" and r[4] == "A"], [("974", "974")]
        )
        self.assertEqual(
            s["problems_by_case"],
            {"hidden missed write": 1, "overlap even with exact delivery": 1},
        )
        common = sheets.generate(RAW, dataclasses.replace(p, common=True))[0]
        self.assertEqual(common["covered_cases"], 1)

    def test_valid_but_unusable(self):
        p = Protocol(Grid())
        for before, after, reason in [
            (b"901,", b"780,", "tied or interleaved copies"),
            (b"901,", b"880,", "delivery error"),
            (b"901,", b"901,", None),
            (b",61\n", b",-0.001\n", "negative hold slack"),
            (b",61\n", b",\n", "hold unknown"),
        ]:
            results = sheets.generate(RAW.replace(before, after, 1), p)[0]
            if reason:
                self.assertIn(reason, results["problems_by_case"])
        nohold = RAW.replace(b",61\n", b",\n")
        self.assertEqual(sheets.generate(nohold, p)[0]["covered_cases"], 0)
        exploratory = dataclasses.replace(p, setup_only=True)
        self.assertEqual(sheets.generate(nohold, exploratory)[0]["covered_cases"], 2)
        self.assertEqual(
            sheets.generate(RAW.replace(b",61\n", b",-0.001\n"), exploratory)[0][
                "covered_cases"
            ],
            0,
        )
        stable = RAW.replace(b",0,2,61", b",2,2,61")
        self.assertIn(
            "no transition", sheets.generate(stable, p)[0]["problems_by_case"]
        )

    def test_bad_roster_and_bad_units(self):
        rows = RAW.splitlines(keepends=True)
        for raw in [
            b"",
            b"".join(rows[:1]),
            RAW + rows[1],
            b"".join(rows[:1] + rows[2:]),
            b"".join(rows[:1] + rows[4:]),
            RAW.replace(b"setup_ps", b"setup_ns"),
            RAW.replace(b"bit,", b"held,"),
            RAW.replace(b",0,2,61", b",0,4,61", 1),
            RAW.replace(b"stride,A,r0", b"stride,A,replaced", 1),
            RAW.replace(b",r0,", b",=X(),", 1),
            RAW.replace(b",1,0,0,", b",4096,0,0,", 1),
            RAW.replace(b",1,0,0,", b",1,1.0,0,", 1),
            RAW.replace(b"control,", b"ref,", 1),
            RAW.replace(b",,,,,55", b",0,,,,55", 1),
            RAW.replace(b"901,", b"9.0001,"),
            RAW.replace(b"901,", b"inf,"),
        ]:
            with self.assertRaises(ValueError, msg=str(raw[:139])):
                parse(raw)
        self.assertEqual(parse(RAW), parse(rows[0] + b"".join(rows[:0:-1])))
        self.assertEqual(
            parse(RAW), parse(b"\xef\xbb\xbf" + RAW.replace(b"\n", b"\r\n"))
        )

    def test_same_stimulus_same_transition(self):
        with self.assertRaisesRegex(ValueError, "across runs"):
            parse(
                b"\n".join(
                    line.replace(b",0,2,61", b",0,6,61")
                    if line.startswith(b"stride,B,")
                    else line
                    for line in RAW.split(b"\n")
                )
            )
        with self.assertRaisesRegex(ValueError, "separator"):
            parse(RAW.replace(b",B,", b",x/y,"))

    def test_real_cli_and_byte_replay(self):
        with tempfile.TemporaryDirectory(prefix="plan-test-") as folder:
            base = Path(folder)
            src = base / "own.csv"
            dest = base / "result"

            def call(*commands, status=0, data=None):
                r = subprocess.run(
                    [sys.executable, "-B", "-m", "clockplan", *commands],
                    cwd=HERE.parent,
                    check=False,
                    input=data,
                    capture_output=True,
                    timeout=180,
                )
                self.assertEqual(r.returncode, status, str(r.stderr[:300]))
                return r.stdout

            call("--demo", "starter", "--export", src)
            self.assertEqual(src.read_bytes(), RAW)
            call("--demo", "starter", "--export", src, status=2)
            call(src, "--out", dest, "--reversal")
            before = {p.name: p.read_bytes() for p in dest.iterdir()}
            self.assertEqual(
                set(before), {"index.html", "cases.csv", "pins.csv", "plan.json"}
            )
            self.assertIsNone(json.loads(before["plan.json"])["budget"])
            self.assertIn(
                b"verified every output byte", call("-", "--verify", dest, data=RAW)
            )
            call(src, "--out", dest, status=2)
            call(src, "--verify", dest, "--common", status=2)
            call(src, "--menu-ps", "21,31", "--step-ps", "1", status=2)
            self.assertEqual(before, {p.name: p.read_bytes() for p in dest.iterdir()})
            for name, raw in before.items():
                (dest / name).write_bytes(raw + b"\n")
                with self.assertRaises(ValueError):
                    sheets.readback(dest, RAW)
                (dest / name).write_bytes(raw)
            call("-", "--verify", dest, status=2, data=RAW + b"\n")
            call(src, "--budget", "-1", status=2)
            call(src, "--first-ps", "", status=2)
            call(src, "--model-ps", "-0.001", status=2)
