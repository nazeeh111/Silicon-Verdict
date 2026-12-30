"""Regression, adversary and cross-implementation controls. Run this file directly."""

import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from fractions import Fraction as Q
from itertools import combinations
from pathlib import Path

import check
import replay
from unfamiliar import HEADER, run_batch

HERE = Path(__file__).resolve().parent


def sample(name):
    return (HERE / (name + ".csv")).read_text()


def panel(n):
    return HEADER + "".join(
        f"C{i},C{j},10000,1,\n" for i, j in combinations(range(n), 2)
    )


def plan(rows, limit=20100, errors=0, losses=0, **opts):
    p = check.decode(rows, limit, errors, losses)
    (doc,) = run_batch(
        [dict(csv=rows, limit=limit, errors=errors, losses=losses, **opts)]
    )
    check.verify(p, doc)
    return p, doc


def repair(rows, limit=20099, errors=0, losses=0):
    opts = ["--limit", str(limit), "--errors", str(errors), "--losses", str(losses)]
    with tempfile.TemporaryDirectory() as d:
        file, proof = Path(d) / "menu.csv", Path(d) / "proof.json"
        file.write_text(rows)
        cmd = [
            "node",
            str(HERE / "plan.cjs"),
            "--repair",
            "--proof",
            str(proof),
            *opts,
            str(file),
        ]
        result = subprocess.run(cmd, capture_output=True, timeout=120, check=False)
        check.need(
            result.returncode == 2
            and b"Abstain" in result.stdout
            and not result.stderr,
            "repair exit",
        )
        report = json.loads(proof.read_bytes(), object_pairs_hook=check.no_duplicates)
        out = subprocess.run(
            [
                sys.executable,
                "-IB",
                str(HERE / "check.py"),
                *opts,
                str(file),
                str(proof),
            ],
            capture_output=True,
            timeout=120,
            check=True,
        )
        check.need(out.stdout.startswith(b"VERIFIED."), "repair failed")
        data = proof.read_bytes()
        retry = subprocess.run(cmd, capture_output=True, timeout=120, check=False)
        check.need(retry.returncode == 1 and proof.read_bytes() == data, "overwrite")
        return check.decode(rows, limit, errors, losses), report


class Comparisons(unittest.TestCase):
    def reject(self, p, doc, *cases):
        for keys, v in cases:
            with self.subTest(key=keys):
                copy = deepcopy(doc)
                head = copy
                for k in keys[:-1]:
                    head = head[k]
                if v is ...:
                    del head[keys[-1]]
                else:
                    head[keys[-1]] = v
                with self.assertRaises((ValueError, KeyError, IndexError, TypeError)):
                    check.verify(p, copy)

    def test_cli_rejection_is_distinct_from_limited(self):
        _, d = plan(HEADER + "A,B,0,1,left\n")
        self.assertEqual(d["status"], "choose")
        _, d1 = plan(HEADER + "A,B,0,1,left\n", errors=1)
        self.assertEqual(d1["status"], "impossible")
        with tempfile.TemporaryDirectory() as case:
            menu = Path(case) / "start.csv"
            proof = Path(case) / "proof.json"
            menu.write_text(HEADER + "A,B,0,1,left\n")
            proof.write_text(json.dumps(d))

            def verify(code, *params):
                out = subprocess.run(
                    [
                        sys.executable,
                        "-IB",
                        str(HERE / "check.py"),
                        *params,
                        str(menu),
                        str(proof),
                    ],
                    capture_output=True,
                    timeout=60,
                    check=False,
                )
                self.assertEqual(out.returncode, code, out.stdout + out.stderr)
                if code == 1:
                    self.assertIn(b"REJECTED", out.stderr)
                if code == 2:
                    self.assertIn(b"INCOMPLETE", out.stdout)

            verify(0)
            for args in [
                ("--errors", "bogus"),
                ("--errors", "1", "--errors", "0"),
                ("--losses=0", "--losses=0"),
                ("--lim", "20100"),
                ("--limit", "020100"),
                ("--errors", "1"),
            ]:
                verify(1, *args)
            menu.write_text(panel(7))
            _, d = plan(panel(7))
            proof.write_text(json.dumps(d))
            verify(2)

    def test_menu_label_swap_is_rejected(self):
        text = (
            sample("menu")
            .replace("Direct", "Temp")
            .replace("Signed", "Direct")
            .replace("Temp", "Signed")
        )
        self.assertEqual(
            check.decode(text)["rows"], check.decode(sample("menu"))["rows"]
        )
        for bad in (
            text,
            sample("menu").replace("10000", "9999", 1),
            sample("menu").replace(",1,", ",2,", 1),
        ):
            with self.assertRaises(ValueError):
                replay.canonical_menu(bad)

    def test_decimal_notes(self):
        p = check.decode(
            HEADER + "A,B,10000,1,left\nB,A,10000,1,right\nA,B,10000,1,lost\n", losses=1
        )
        header = "row,left_low,left_high,right_low,right_high,side\n"
        left = "1,1,1.01,1,2,L\n"
        right = "2,1,1.1,1,1,R\n"
        missed = "3,1,1.010000000001,1,2,X\n"
        self.assertEqual(check.verify_notes(p, header + left + right + missed), 3)
        for r in (
            left + left,
            left.replace("1.01", "1.02"),
            left.replace("L", "R"),
            missed.replace("1.010000000001", "1.01"),
            right.replace("1.1", "0.9"),
        ):
            with self.assertRaises(ValueError):
                check.verify_notes(p, header + r)

    def test_normalized_menu(self):
        text = sample("menu").replace(",", "\t").replace("\n", "\r\n")
        _, doc = plan("\ufeff" + text)
        self.assertEqual(
            (doc["cost"], doc["fixed"]["cost"], len(doc["tree"])), (3, 6, 15)
        )

    def test_malformed(self):
        raw = [
            "A,A,0,1,",
            "B,b,1,2,",
            "=A,B,1,2,",
            "A,C,1,0,",
            "A,B,0,1",
            "A,B,0,01,",
            "A,B,-1,1,",
            "A,B,10000001,1,",
            "A,B,0,1000001,",
            "A,B,0,1,left,",
            "A,B,0,1,Right?",
            "A,B,1.5,1,",
            "A,Ω,1,1,",
        ]
        menus = [HEADER + line + "\n" for line in raw] + [
            HEADER + "A,B,0,1,\n" * 65,
            panel(12),
        ]
        proposals = (
            [{"csv": m} for m in menus]
            + [{"csv": HEADER + "A,B,1,1,lost\n"}]
            + [
                dict(csv=sample("menu"), **{k: v})
                for k, v in [
                    ("limit", True),
                    ("limit", 10000001),
                    ("losses", 65),
                    ("errors", 3),
                ]
            ]
        )
        for record in run_batch(proposals):
            self.assertIn("error", record)
        for text in menus:
            with self.assertRaises(ValueError):
                check.decode(text)
        with self.assertRaises(ValueError):
            json.loads('{"cost":7,"cost":8}', object_pairs_hook=check.no_duplicates)

    def test_upper_and_lower_policy(self):
        p, d = plan(sample("menu"))
        self.reject(
            p,
            d,
            (["problem", "limit"], 20101),
            (["audit", "risk", 0], "0"),
            (["audit", "best"], False),
            (["cost"], 4),
            (["tree", d["history"], "test"], True),
            (["tree", next(k for k in d["tree"] if k != d["history"])], ...),
            (["refusal", d["history"]], ...),
            (["refusal", "LLLLLL"], "cut"),
            (["fixed", "tests", 0], d["fixed"]["tests"][1]),
            (["fixed", "cost"], 5),
            (["fixed", "obstructions"], ["LLLLLL"]),
            (["history"], "L....."),
        )
        wrong = check.decode(sample("menu").replace("Signed,10000", "Signed,10001", 1))
        with self.assertRaises(ValueError):
            check.verify(wrong, d)

    def test_sunk_costs_and_counter_strategy(self):
        p, d = plan(sample("partial"), losses=1)
        self.assertEqual(
            (d["tree"][d["history"]]["test"], d["cost"], d["fixed"]["cost"]),
            (2, 10, 12),
        )
        self.reject(
            p,
            d,
            (["refusal", d["history"]], "cut"),
            (["refusal", d["history"]], "." * 7),
            (["problem", "rows", 6, 4], "."),
        )

    def test_nontrivial_fixed_lower_bound(self):
        # A case from the generated batch where counting alone does not suffice.
        rows = HEADER + (
            "Ochre,Ink,10000,1,\nAsh,Ink,23500,4,\nMica,Ink,23500,7,\n"
            "Mica,Ochre,23500,4,left\nAsh,Ochre,1,3,\nAsh,Mica,1000,6,left\n"
        )
        p, d = plan(rows, 25000)
        self.assertEqual((d["cost"], d["fixed"]["cost"]), (5, 8))
        self.reject(p, d, (["fixed", "obstructions"], []))

    def test_faults_and_missing_results(self):
        p, d = plan(sample("repeat"), errors=1, losses=1)
        self.assertEqual((d["cost"], d["fixed"]["cost"]), (4, 4))
        self.reject(p, d, (["tree", "X..."], ...), (["problem", "errors"], 0))
        p, d = plan("\n".join(sample("repeat").splitlines()[:-1]), errors=1, losses=1)
        self.assertEqual(d["status"], "impossible")
        self.assertEqual(d["final"]["risk"], [None, None])
        self.reject(
            p, d, (["final", "witness", 0, "ignored"], []), (["completion"], "XXX")
        )
        p, d = plan(
            HEADER + ("F,G,1000,1,left\n" * 3) + ("F,G,1000,1,right\n" * 2), errors=2
        )
        self.assertEqual(
            (d["status"], d["audit"]["best"], d["audit"]["risk"]),
            ("choose", 0, ["1000", None]),
        )

    def test_tight_cycle(self):
        p, d = plan(sample("cycle"), 20099)
        self.assertEqual(d["final"]["risk"], ["20100"] * 3)
        self.reject(
            p,
            d,
            (["completion"], "LL."),
            (["final", "witness", 1, "scale"], "10"),
            (["final", "witness", 2, "values", 2], "2"),
            (["final", "safe"], True),
        )
        _, d = plan(sample("cycle"), 20100)
        self.assertEqual(d["cost"], 0)
        _, d = plan(HEADER + "A,B,1,1,left\nB,C,1,1,left\n", 2)
        self.assertEqual((d["audit"]["risk"][0], d["status"]), ("3", "impossible"))

    def test_limits_do_not_certify(self):
        _, d = plan(sample("menu"), work=1)
        self.assertEqual(d["status"], "limited")
        p, d = plan(panel(7), 20099)
        self.assertEqual(d["status"], "limited")
        self.reject(p, d, (["status"], "impossible"))
        _, d = plan(panel(7), 40605, losses=1)
        self.assertEqual(d["status"], "impossible")

    def test_resume_and_large_bound(self):
        cases = []
        rows = panel(11).splitlines()
        for taken in ((), (1,), (1, 20), (1, 20, 35)):
            out = rows.copy()
            for k in taken:
                out[k] += "right"
            cases.append({"csv": "\n".join(out) + "\n", "limit": 40605})
        for k, (q, d) in enumerate(zip(cases, run_batch(cases), strict=True)):
            p = check.decode(q["csv"], q["limit"])
            check.verify(p, d)
            self.assertEqual(
                (d["cost"], d["fixed"]["cost"]), (10 - k, (11 - k) * (10 - k) // 2)
            )
        self.reject(
            p,
            d,
            (["fixed", "tests"], d["fixed"]["tests"][:-1]),
            (["refusal", d["history"]], ...),
        )

    def test_champion_can_actually_lose(self):
        prices = [Q(101, 100) ** i for i in range(4)]
        _, doc = plan(sample("menu"))
        for method in replay.METHODS:
            largest = max(x[0] for x in replay.all_paths(prices, method, doc["tree"]))
            if method == "champion":
                self.assertEqual(largest, Q(1030301, 1000000))
            else:
                self.assertLessEqual(largest, replay.TARGET)

    def test_incomplete_graph(self):
        p, r = repair(sample("interrupted"), 20100)
        self.assertEqual(r["extra"]["pair"], [0, 3])
        self.assertEqual(r["extra"]["pass"]["problem"]["rows"][-1][2], 10000)
        self.assertIsNone(r["target"]["pass"])
        self.reject(
            p,
            r,
            (["extra", "pass", "problem", "rows", 1, 2], 0),
            (["extra", "pair"], [1, 3]),
            (["extra", "fail"], None),
        )

    def test_unavailable_single_repair_and_thresholds(self):
        p, r = repair(sample("menu"))
        self.assertEqual(len(r["extra"]["failures"]), 6)
        self.assertEqual(r["cap"]["pass"]["problem"]["rows"][0][2], 9999)
        self.assertEqual(r["target"]["pass"]["problem"]["limit"], 20100)
        self.reject(
            p,
            r,
            (["extra", "failures", 3], ...),
            (["cap", "fail"], None),
            (["target", "fail", "problem", "limit"], 20098),
            (["cap", "pass", "problem", "rows", 3, 2], 9990),
        )

    def test_past_bounds_protected(self):
        p, r = repair(sample("cycle"))
        self.assertIsNone(r["cap"]["pass"])
        self.assertEqual(r["extra"]["pass"]["problem"]["rows"][-1][2], 9999)
        self.reject(
            p,
            r,
            (["cap", "fail", "problem", "rows", 0, 2], 9999),
            (["original", "status"], "limited"),
        )
        p, r = repair(sample("pair"))
        self.assertEqual(r["cap"]["pass"]["problem"]["rows"][0][2], 20099)
        self.assertEqual(r["extra"]["pass"]["problem"]["rows"][-1][2], 20099)
        self.assertIsNone(r["extra"]["fail"])


if __name__ == "__main__":
    unittest.main()
