"""Boundary, transport and evidence tests for the public planner and its reader."""

import json
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

import read_schedule
import schedule
import strict

HERE = Path(__file__).resolve().parent
EXAMPLE = (HERE / "jobs.csv").read_text()
HEADER = "design,job,effort,period\n"


class Proof(unittest.TestCase):
    def step(self, csv, limit=20100):
        result = schedule.frontier(schedule.parse(csv), limit)
        self.assertIn("VERIFIED", read_schedule.check(csv, limit, result))
        self.assertEqual(
            result, schedule.frontier(schedule.parse(result["menu"]), limit)
        )
        return result

    def test_knife_edge(self):
        at = self.step(EXAMPLE)
        self.assertEqual(at["next"], ["Delta", "corner2"])
        self.assertEqual(at["worst_case_effort"], 3)
        self.assertEqual(at["best_case_effort"], 3)
        self.assertEqual(at["minimum_stop_ppm"], 214405)
        below = self.step(EXAMPLE, 20099)
        self.assertEqual(below["worst_case_effort"], 12)
        self.assertEqual(below["unresolved"], ["Fold", "Delta"])
        self.assertEqual(self.step(EXAMPLE, 214405)["choice"], "Direct")
        self.assertIsNone(self.step(EXAMPLE, 214404)["choice"])
        observed = EXAMPLE.replace("2,3,", "2,3,10202")
        self.assertEqual(self.step(observed)["choice"], "Direct")
        self.assertEqual(self.step(observed, 20099)["next"], ["Fold", "corner2"])
        self.assertEqual(
            self.step(observed.replace("10202", "8831"))["choice"], "Delta"
        )

    def test_unobserved(self):
        c = HEADER + "One,A,3,\nTwo,B,2,\nOne,C,1,\nThird,A,17,\n"
        result = self.step(c, 10_000_000)
        self.assertEqual(result["next"], ["One", "C"])
        self.assertEqual(result["worst_case_effort"], 23)
        self.assertEqual(result["best_case_effort"], 20)
        self.assertIsNone(result["minimum_stop_ppm"])
        self.assertEqual(result["favorable_choice"], "Two")
        c = c.replace("17,", "17,0.01")
        self.assertIsNone(self.step(c, 10_000_000)["choice"])
        c2 = c.replace("3,\n", "3,1\n").replace("2,\n", "2,1\n")
        self.assertEqual(self.step(c2)["choice"], "Third")

    def test_ties_and_extreme_decimals(self):
        line = HEADER + "B,X,1,101/100\nA,Y,1,1.01\nA,Z,4,\n"
        self.assertEqual(self.step(line, 0)["choice"], "B")
        limit = "9" * 80 + "." + "9" * 40
        self.step(HEADER + f"X,high,1,{limit}\nY,low,1,1\n")
        tiny = "0." + "0" * 39 + "1"
        big = "9" * 79
        raw = HEADER + f"Alpha 1,job A,1,{big}\nB,job A,2,{tiny}\nB,job B,1,\n"
        record = self.step(raw)
        self.assertEqual(record["minimum_stop_ppm"], (int(big) * 10**40 - 1) * 10**6)
        self.assertEqual(Fraction(record["lower"]["B"]), Fraction(1, 10**40))
        self.assertIsNone(record["choice"])

    def test_strict_claim_stands_or_falls_on_first_reports(self):
        margins = strict.margins()
        self.assertEqual(len(margins), 6)
        self.assertEqual(int(min(margins.values())), 356)
        sample = {m: {17: Fraction(101)} for m in strict.verify.M}
        sample["Fold"] = {s: Fraction(100) for s in strict.verify.S}
        self.assertEqual(strict.gap(sample, "Fold"), 1)
        for missing in ({17: 100}, {17: 99}, {}):
            with self.assertRaises(ValueError):
                strict.gap(sample | {"Direct": missing}, "Fold")
        with self.assertRaises(ValueError):
            strict.gap(sample, "Direct")

    def test_favorable_is_not_a_forecast(self):
        raw = HEADER + "A,f,1,101\nB,g,1,100\n"
        broad = self.step(raw)
        self.assertEqual(broad["choice"], "B")
        self.assertEqual(broad["favorable_choice"], "A")
        self.assertNotIn("possible_winner", broad)
        self.assertEqual(self.step(raw, 0)["favorable_choice"], "B")

    def test_transport(self):
        ordinary = self.step(EXAMPLE)
        decorated = "\ufeff" + EXAMPLE.replace("Direct,", '"Direct",').replace(
            "\n", "\r\n"
        )
        self.assertEqual(ordinary, self.step(decorated))
        self.assertEqual(self.step(EXAMPLE.replace("8400", "16800/2")), ordinary)
        with self.assertRaises(ValueError):
            read_schedule.check(EXAMPLE.replace("8400", "8401"), 20100, ordinary)
        with self.assertRaises(ValueError):
            read_schedule.check(EXAMPLE.replace("2,9,", "2,8,"), 20100, ordinary)
        with self.assertRaises(ValueError):
            read_schedule.check(EXAMPLE, 20101, ordinary)
        for k in ordinary:
            change = False if ordinary[k] is None else None
            with self.subTest(k=k), self.assertRaises(ValueError):
                read_schedule.check(EXAMPLE, 20100, ordinary | {k: change})
        for extra in ({"err": 0}, {"best_case_effort": 3.0}, {"limit_ppm": True}):
            with self.assertRaises(ValueError):
                read_schedule.check(EXAMPLE, 20100, ordinary | extra)

    def test_refuse_bad_input(self):
        bad = [
            "",
            "A,a,1,0\n",
            "A,a,0,1\n",
            "A,a,01,\n",
            "A,a,1000001,\n",
            "A,a,1,NaN\n",
            "A,a,1,1e6\n",
            "A,a,1,1/0\n",
            "A,a,1,-1\n",
            "A,a,1,0.0\n",
            "A,a,1,1,1\n",
            "A,a,1,1\nA,A,2,1\n",
            "A,a,1,1\na,c,2,\n",
            "A,a,1,1\nA,a,1,1\n",
            "=A,X,3,\n",
        ]
        for line in bad:
            for parse in (schedule.parse, read_schedule.parse):
                with self.subTest(line=line), self.assertRaises(ValueError):
                    parse(HEADER + line + "B,b,10,5\n")
        for limit in (False, 0.0, -1, 10000001):
            with self.assertRaises(ValueError):
                schedule.frontier(schedule.parse(EXAMPLE), limit)

    def test_cli_write_once(self):
        with tempfile.NamedTemporaryFile(suffix=".csv", delete_on_close=False) as f:
            f.close()
            data = Path(f.name)
            receipt = data.with_suffix(".proof")
            self.assertFalse(receipt.exists())
            self.addCleanup(receipt.unlink, missing_ok=True)
            data.write_text(EXAMPLE)

            def cli(script, *options, ok=True):
                p = subprocess.run(
                    [sys.executable, "-IB", HERE / script, data, *map(str, options)],
                    cwd=data.parent,
                    capture_output=True,
                    timeout=30,
                    check=False,
                )
                self.assertEqual(p.returncode, 0 if ok else 1, p.stderr)
                self.assertNotIn(b"Traceback", p.stderr)
                return p.stdout

            cli("schedule.py", "--proof", receipt)
            original = receipt.read_bytes()
            cli("schedule.py", "--proof", receipt, ok=False)
            self.assertEqual(receipt.read_bytes(), original)
            self.assertIn(b"VERIFIED", cli("read_schedule.py", receipt))
            cli("read_schedule.py", receipt, "--limit", 20099, ok=False)
            for script, args in [("read_schedule.py", [receipt]), ("schedule.py", [])]:
                cli(script, *args, "--limit", 0, "--limit", 20100, ok=False)
            self.assertEqual(json.loads(original), self.step(EXAMPLE))
            for bad in (b'{"next": null,' + original[1:], b"NaN", b"[", b"x" * 4000001):
                receipt.write_bytes(bad)
                cli("read_schedule.py", receipt, ok=False)


if __name__ == "__main__":
    unittest.main()
