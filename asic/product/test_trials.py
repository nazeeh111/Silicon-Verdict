"""Protocol controls. The synthetic timing rows have no path to published observations."""

import gzip
import json
import unittest
from copy import deepcopy
from decimal import Decimal

from . import caseview, chains, pincheck, preflight, proof, sampler, trials
from . import conditioned as replay


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = json.loads(gzip.decompress(preflight.BUNDLE.read_bytes()))
        cls.gates = raw["mapped.v"].encode()
        cls.job = json.loads(raw["proof.json"])
        for key in ("source", "area_um2"):
            cls.job.pop(key)
        cls.logs = {
            k.split("/")[-1]: v for k, v in raw.items() if k.startswith("certificates/")
        }
        cls.conditions = {c: 1000000 for c in caseview.CORNERS}

    def test_archive(self):
        trials.formal(self.job, self.gates, self.logs)
        a = deepcopy(self.logs)
        a["controller.ys"] = a["controller.ys"].replace("controller", "assembly")
        self.assertRaises(ValueError, trials.formal, self.job, self.gates, a)
        self.assertRaises(
            ValueError, trials.formal, self.job, self.gates + b"\n", self.logs
        )

    def test_launch_roles(self):
        body = caseview.command(self.gates)
        self.assertIn("llength $body] != 96", body)
        regs = proof.register_map(self.gates.decode())
        cols = {i: k for k, (i, v) in regs.items()}
        cases = [
            {
                "path_type": "max",
                "type": "check",
                "source_clock_edge": "rise",
                "target_clock_edge": "rise",
                "source_clock": "clk",
                "target_clock": "clk",
                "startpoint": cols[96 + i % 16] + "/Q",
                "endpoint": cols[i] + "/D",
                "slack": Decimal("1.9e-8"),
            }
            for i in range(96)
        ]
        result = caseview.bit_rows(cases, regs, "mask", "max")
        self.assertEqual(result["0"]["fs"], 1000000)
        self.assertRaises(ValueError, caseview.bit_rows, cases, regs, "data", "max")
        cases[80]["startpoint"] = cols[97] + "/Q"
        self.assertRaises(ValueError, caseview.bit_rows, cases, regs, "mask", "max")

    def test_trials(self):
        c = self.conditions
        u, v = 257, 256
        margin = [2000000, 2100000, 2250000, 2300000]
        limits = {k: [[m, m] for m in margin] for k in c}
        rows = []
        for n, m in zip((0, 5, 1, 4), margin, strict=True):
            start, end = f"source{n}/Q", f"capture{n}/D"
            rows.append(
                {
                    "output": 0,
                    "bit": 0,
                    "launch": 0,
                    "lane": n,
                    "path": [["q", 1, start, f"inv{n}/A"], ["d", 0, f"inv{n}/Y", end]],
                    "case": {},
                    "side": {},
                    "launch_q": start,
                    "capture_d": end,
                    "timing": {k: {"period_ps": [m // 1000, m // 1000]} for k in c},
                }
            )
        first = {
            **replay.pairs.answer(u, v),
            "bit": 0,
            "launch": 0,
            "rows": rows,
            "assignment": [0, 5, 1, 4],
            "score": sampler.bounds(limits, c),
            "envelopes_fs": limits,
        }
        book = {
            "comparisons": {
                sampler.name(k): {
                    "totals": {"eligible": 0},
                    "target": None,
                    "references": [],
                }
                for k in chains.COMPARISONS
            },
            "physical": False,
            "approved": False,
            "controls_fs": c,
        }
        book["comparisons"][sampler.name((0, 1))] = {
            "totals": {"eligible": 1},
            "target": first,
            "references": [{**first, "rank": 0}],
        }
        tasks = replay.entries(book)
        requests = replay.requests(tasks)
        self.assertEqual(len(requests), 24)
        readings = {}
        for code, (row, command) in requests.items():
            self.assertIn("-fall_through", command)
            self.assertIn("-rise_to", command)
            pins = [
                {"pin": pin, "sv_transition": "v" if pol else "^"}
                for w, pol, a, b in row["path"]
                for pin in (a, b)
            ]
            period = row["timing"]["ff"]["period_ps"][0]
            readings[code] = json.dumps(
                {
                    "checks": [
                        {
                            "type": "check",
                            "path_type": "max",
                            "startpoint": row["launch_q"],
                            "endpoint": row["capture_d"],
                            "source_path": pins,
                            "slack": (20000 - period) * 1e-12,
                        }
                    ]
                }
            )
        good = replay.analyze(book, readings)
        self.assertEqual(good["groups"]["target"]["strict_25ps"], 1)
        code = next(iter(readings))
        altered = json.loads(readings[code])
        altered["checks"][0]["source_path"][0]["sv_transition"] = "^"
        bad = replay.analyze(book, {**readings, code: json.dumps(altered)})
        self.assertEqual(bad["tally"]["divergent"], 1)
        self.assertEqual(bad["groups"]["reference"]["missing"], 1)
        readings[code] = json.dumps({"checks": []})
        self.assertEqual(replay.analyze(book, readings)["tally"]["missing"], 1)
        readings.pop(code)
        self.assertRaises(ValueError, replay.analyze, book, readings)
        first["mask"] ^= 1
        self.assertRaises(ValueError, replay.entries, book)

    def test_identifier(self):
        self.assertEqual(pincheck.pin("bank0.g0/A"), "dut.\\bank0.g0 .A")
        self.assertRaises(ValueError, pincheck.pin, "alias;wrong/A")
