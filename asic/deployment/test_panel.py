"""Exercise lane binding and selection without timing any new program."""

import copy
import json
import unittest

from . import panel as p
from . import stage as s


def known():
    """Use the three disclosed SV5 programs and their exact source strings."""
    arms = {}
    pools = {}
    for arm, (t, x, y, m, n, _) in zip(p.ARMS, s.previous.ROSTER.values(), strict=True):
        pools[t, m] = s.previous.source(t, m)
        pools[t, n] = s.previous.source(t, n)
        arms[arm] = {
            "coefficients": [x, y],
            "methods": [m, n],
            "task": t,
            "sha256": [p.sha(pools[t, i].encode()) for i in (m, n)],
        }
    return arms, pools


def fixture():
    """Hand-defined artificial costs. No candidate or tool output is used."""
    frame = json.loads(p.issue.digits.SCHEDULE.read_bytes())
    labels = frame["sample"] + frame["stress"]
    pool = {}
    choices = {}
    for index, t in enumerate(labels):
        keys = p.judgment.METHODS
        byname = {m: {"source": t + m} for m in keys}
        if index != 1:
            byname["learned"] = byname["signed"]
        pool[t] = byname
        table = {k: {m: 20 + q for q, m in enumerate(keys)} for k in p.TOOLS}
        table["mapped_fs"]["signed"] = 19
        if index == 2:
            table["route_ps"]["digits"] = 2
        if index == 3:
            table["ticks"]["digits"] = 999999
        choices[t] = {"cost": table}
    return frame, {"programs": pool}, {"choices": choices}


class Projects(unittest.TestCase):
    def test_original(self):
        arms, pools = known()
        projects = s.pair(arms, pools)
        for side, kit in projects.items():
            lanes = p.assignments(arms, side)
            for k, row in lanes.items():
                task = row["task"]
                method = row["method"]
                body = kit["src/project.v"].decode()
                self.assertIn(f"sv_{task}_{method} lane_{k} ", body)
                self.assertIn(
                    pools[task, method].replace(
                        "module dut(", f"module sv_{task}_{method}("
                    ),
                    body,
                )
            self.assertEqual(
                kit["test/tb.sv"], (s.previous.BASE / "tb.sv").read_bytes()
            )
        self.assertIn(b"2 and 5 | 3A + 27Q, Direct", projects["base"]["docs/info.md"])
        self.assertIn(
            b"3 and 4 | 3A + 27Q, Direct", projects["exchange"]["docs/info.md"]
        )
        for i in range(2, 14):
            self.assertEqual(s.oracle(arms, i, "q"), s.previous.gold(i, "q"))
        for a, b in ((205, 2), (0, 0), (255, 255), (53, 77), (18, 174)):
            for n in range(4):
                self.assertEqual(s.closed(arms, a, b, n), s.previous.words(a, b, n))

    def test_assignment(self):
        arms, pools = known()
        a, b = [p.assignments(arms, k) for k in p.SIDES]
        for i in range(2, 14):
            self.assertEqual(a[i], b[i ^ 1])
            self.assertEqual(a[i]["arm"], b[i]["arm"])
            self.assertNotEqual(a[i]["method"], b[i]["method"])
        pools[next(iter(pools))] += " "
        with self.assertRaisesRegex(ValueError, "digest drift"):
            s.pair(arms, pools)

    def test_allocation(self):
        frame, trial, cost = fixture()
        result = p.allocate(frame, trial, cost)
        choices = result["arms"]
        self.assertEqual([x["task"] for x in choices.values()], frame["sample"][:3])
        self.assertTrue(result["digit_conflict"])
        self.assertEqual(choices["digits"]["methods"], ["digits", "signed"])
        alternative = copy.deepcopy(trial)
        q = alternative["programs"][frame["sample"][2]]
        q["digits"] = q["signed"]
        next_case = p.allocate(frame, alternative, cost)
        self.assertFalse(next_case["digit_conflict"])
        self.assertEqual(next_case["arms"]["digits"]["task"], frame["sample"][3])
        q = alternative["programs"][frame["sample"][1]]
        q["learned"] = q["binary"]
        with self.assertRaisesRegex(ValueError, "no distinct compiler"):
            p.allocate(frame, alternative, cost)

    def test_data_identity(self):
        self.assertEqual(p.hashfile(p.BASE / "plan.md"), p.PLAN)
        for a, b, v in ((1, 1, "tie"), (1, 2, "first"), (2, 1, "second")):
            self.assertEqual(p.role(a, b), v)


if __name__ == "__main__":
    unittest.main()
