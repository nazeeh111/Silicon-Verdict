"""Stress cases checked against independent scalar and combinatorial oracles."""

import itertools
import json
import random
import sys
import unittest
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_decisions as judge
import check_graph as scalar
import decision
import ledger
import robust as r
import sdf


def brute(data, policy):
    both = []
    allowed = []
    for m, line in data.items():
        others = [row for name, row in data.items() if name != m]

        def lost(row, content=line):
            return (
                bool(judge.flat(content))
                and judge.ratio(
                    judge.flat(content), judge.flat(row), policy.band, policy.local
                )
                > 1 + policy.excess
            )

        both.append(any(all(row.values()) and lost(row) for row in others))
        if all(line.values()) and all(
            judge.flat(row) and not lost(row) for row in others
        ):
            allowed.append(m)
    if allowed:
        return "certified", allowed
    if all(both):
        return "impossible", []
    return "continue", []


class Verify(unittest.TestCase):
    def test_interior(self):
        # A rises between two rival lines. A wins at both ends but loses
        # at their intersection at 1. A single reported rival line fails too.
        data = {"A": {"m": [[51, 50]]}, "B": {"n": [[80, 20], [20, 80]]}}
        self.assertEqual(r.assessment(data, "A", ends_only=True)["excess"], "0")
        self.assertEqual(r.assessment(data, "A")["excess"], "1/100")
        self.assertEqual(r.assessment(data, "A")["scale"], "1")
        self.assertEqual(r.assessment(data, "B")["scale"], "4/5")
        zero = decision.Policy(local=Q(0))
        self.assertEqual(decision.stage(data, zero)["status"], "impossible")
        near = decision.Policy(local=Q(0), excess=Q(1, 100))
        self.assertEqual(decision.stage(data, near)["choice"], "A")
        self.assertEqual(r.radius(data, "A", tolerance=Q(1, 100))["radius"], "0")

    def test_false_single_path(self):
        jobs = {"A": {"one": [[50, 50], [3, 96]]}, "B": {"two": [[51, 50]]}}
        # The active A path at 1 misses a switch near 1.02.
        self.assertGreater(Q(r.assessment(jobs, "A")["excess"]), 0)
        del jobs["A"]["one"][1]
        self.assertEqual(r.assessment(jobs, "A")["excess"], "0")

    def test_anchors(self):
        data = {
            "A": {"x": [[50, 50]], "y": [[45, 42]]},
            "B": {"x": [[54, 46]], "y": [[51, 42]]},
            "C": {"x": [[70, 80]], "y": []},
        }
        ans = decision.stage(data, decision.Policy(local=Q(0)))
        self.assertEqual(ans["status"], "impossible")
        self.assertEqual(ans["proof"]["jobs"], 5)
        data["C"]["x"] = []
        self.assertEqual(decision.stage(data)["next"], ["C", "x"])

    def test_constant_and_tie(self):
        data = {"A": {"1": [[100, 0]]}, "B": {"1": [[100, 0]]}}
        self.assertEqual(r.radius(data, "A")["radius"], "1")
        self.assertEqual(decision.stage(data)["choice"], "A")
        data["A"]["1"] = [[70, 30]]
        self.assertEqual(r.radius(data, "A", (Q(1), Q(1)))["radius"], "0")
        self.assertEqual(r.radius(data, "B", (Q(1), Q(1)))["radius"], "0")
        with self.assertRaisesRegex(ValueError, "fractions"):
            decision.Policy(local=0.1)

    def test_independent_menus(self):
        rng = random.Random(503175)
        counts = {}
        for i in range(160):
            n = 2 + i % 3
            seeds = 1 + i % 2
            labels = [f"D{k}" for k in range(n)]
            jobs = {
                m: {
                    str(s): [
                        [rng.randrange(1, 30), rng.randrange(25)]
                        for _ in range(1 + rng.randrange(3))
                    ]
                    for s in range(seeds)
                }
                for m in labels
            }
            p = decision.Policy(
                local=Q(rng.randrange(6), 10), excess=Q(rng.choice([0, 1, 3, 8]), 10)
            )
            if i % 3 == 0:
                jobs[rng.choice(labels)]["0"] = []
            ans = decision.stage(jobs, p)
            verdict, names = brute(jobs, p)
            self.assertEqual(verdict, ans["status"])
            counts[verdict] = counts.get(verdict, 0) + 1
            if names:
                self.assertIn(ans["choice"], names)
            judge.decisions(jobs, ans["bounds"], p.band, p.local)
            if verdict == "continue":
                m, s = ans["next"]
                self.assertFalse(jobs[m][s])
                continue
            certificate = ans["proof"]
            ids = [(m, s) for m, row in jobs.items() for s, v in row.items() if v]

            def proves(pairs, base=jobs, rule=p, label=verdict, w=ans["choice"]):
                sub = {
                    m: {s: z if (m, s) in pairs else [] for s, z in v.items()}
                    for m, v in base.items()
                }
                state, valid = brute(sub, rule)
                return state == label and (w is None or w in valid)

            retained = [(m, s) for m, v in certificate["add"].items() for s in v]
            self.assertEqual(len(retained), certificate["jobs"])
            self.assertTrue(proves(retained))
            self.assertFalse(
                any(proves(u) for u in itertools.combinations(ids, len(retained) - 1))
            )
            if names:
                x = ans["choice"]
                rad = r.radius(jobs, x, p.band, p.excess)
                judge.radius(jobs, x, p.band, p.excess, rad)
        self.assertEqual(set(counts), {"continue", "certified", "impossible"})
        print("160 independently checked menus", counts, flush=True)

    def test_change_network(self):
        timing, cells = ledger.files("rtl")
        tag = "rtl-mask-Loop-17"
        text = timing[tag]["sdf"]
        wired = cells[tag]["cells"]
        links = sdf.build(text, wired)
        found = list(sdf.longest(links))
        alt, _ = scalar.unpack(text, wired)
        self.assertEqual(scalar.certify(alt, found), 3 * len(found))
        bad = found.copy()
        bad[0] = (bad[0][0] + 1, bad[0][1])
        with self.assertRaises(ValueError):
            scalar.certify(alt, bad)
        for wrong in (
            text.replace("1ps", "1ns", 1),
            text.replace("INTERCONNECT ", "UNKNOWN ", 1),
            text.replace("(posedge CLK)", "(negedge CLK)", 1),
            text[:-3],
        ):
            with self.assertRaises(ValueError):
                sdf.build(wrong, wired)
        sed = next(i for i, cell in wired.items() if "CLK" in cell[-1])
        wired[sed][-1]["CLK"] = 987654321
        with self.assertRaises(ValueError):
            sdf.build(text, wired)

    def test_published_counterexample(self):
        study = json.loads((HERE / "decisions.json").read_bytes())
        paths = json.loads((HERE / "paths.json").read_bytes())
        row = study["panel"]["13-31"]
        self.assertEqual(row["main"]["winners"][1]["scale"], "137/161")
        for name in ("05-15", "05-23"):
            rec = study["smoothing"][name]
            nxt = rec["main"]["local"]["exact"]["extra"]
            self.assertEqual(nxt["add"]["Fold"], ["97"])
            nxt["add"]["Fold"] = ["53"]
            with self.assertRaisesRegex(ValueError, "coverage"):
                judge.check_case(name, paths["smoothing"][name], rec, True)


if __name__ == "__main__":
    unittest.main()
