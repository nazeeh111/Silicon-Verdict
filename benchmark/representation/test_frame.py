"""Run as a standalone script so the historical compiler keeps its original imports."""

import copy
import json
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction as F
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch

import decisions as d
import fixture
import frame as f
import presentation as p

SYNTHETIC = (
    "module wrapper(clk, rstn, a, b, y);\n  wire _0_;\n  wire _1_;\n"
    + ("  sg13cmos5l_buf_1 _2_ (\n    .A(_0_),\n    .X(_1_)\n  );\n")
    + "".join(
        f"  sg13cmos5l_dfrbpq_1 bank{v}{i} (\n    .D(_1_),\n    .Q(q{i}),\n    .CLK(clk)\n  );\n"
        for v in "ABZ"
        for i in range(8)
    )
    + "endmodule\n"
)


def old_inputs(book):
    fixtures = {}
    for key in book["sample"] + book["stress"]:
        for m in f.METHODS:
            label = key + "_" + m
            src = book["programs"][key][m]["source"]
            fixtures[label] = {
                "map": {
                    "task": key,
                    "method": m,
                    "rtl": src,
                    "proof": True,
                    "mapped": f.sha((label + "-base").encode()),
                    "ideal": {
                        "period_fs": 2_000_000,
                        "limit_violations": 0,
                        "setup_slack_fs": [18_000_000] * 8,
                        "setup_path": ["bankA0", 0],
                        "hold_path": ["bankB1", 1],
                        "hold_slack_fs": [100] * 8,
                        "hold_fs": 100,
                    },
                },
                "fpga": {
                    "task": key,
                    "method": m,
                    "rtl_sha256": src,
                    "sat": "pass",
                    "ticks": 18,
                    "depth": 15,
                    "route_ps": 16_000,
                    "seed_11_ps": 15000,
                    "seed_29_ps": 16000,
                    "seed_47_ps": 17000,
                },
                "identities": {k: f.sha((label + "-" + k).encode()) for k in f.ORDER},
            }
    return fixtures


class Programs(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = f.read()

    def test_independent_frame(self):
        all_ids = [f"k{x}x{y}" for x, y in combinations(range(97, 128, 2), 2)]
        all_ids.sort(key=lambda k: f.sha(("sv-presentation-1|" + k).encode()))
        self.assertEqual(all_ids[:24], self.book["sample"])
        remaining = sorted(all_ids[24:], key=lambda k: -self.book["risk"][k])
        self.assertEqual(remaining[:8], self.book["stress"])
        self.assertEqual(len(self.book["programs"]), 32)
        self.assertTrue(set(self.book["risk"]).isdisjoint(f.training()))
        with fixture.register(self.book) as jobs:
            self.assertEqual(len(set(jobs)), 160)
            for k, m in jobs:
                g = fixture.p.Graph(*f.task(k), m)
                self.assertEqual(
                    g.render(), fixture.p.flow.Graph(*f.task(k), m).render()
                )
                for a, b in ((0, 1), (1, 0), (255, 255), (49, 183)):
                    row = [a, b]
                    for op, i, j in g.ops:
                        if op == "+":
                            val = row[i] + row[j]
                        elif op == "-":
                            val = row[i] - row[j]
                        elif op == "*":
                            val = row[i] * j
                        else:
                            self.assertEqual(op, "<<")
                            val = row[i] << j
                        row.append(val % 256)
                    self.assertEqual(row[-1], (g.x * a + g.y * b) % 256)

    def test_regression_via_pair_differences(self):
        # For four records, sum over pair differences divided by four gives
        # the same gradient as centering. This computes it without centering.
        params = list(map(F, self.book["beta_fs"]))
        gradient = [16 * x for x in params]
        for row in f.training().values():
            for (x, a), (y, b) in combinations(row.values(), 2):
                diff = [i - j for i, j in zip(x, y, strict=True)]
                err = sum(q * r for q, r in zip(diff, params, strict=True)) - (a - b)
                gradient = [g + err * u for g, u in zip(gradient, diff, strict=True)]
        self.assertEqual(gradient, [0] * 8)
        self.assertEqual(params[-1], 0)

    def test_no_routed_features(self):
        base = old_inputs(self.book)
        choice = d.choices(self.book, base)
        for q in choice.values():
            self.assertEqual(
                {q["pick"][k] for k in ("ideal", "ticks", "depth", "fpga")}, {"signed"}
            )
            self.assertEqual(q["pairs"]["signed+fold"], "signed")
            self.assertEqual(len(q["pairs"]), 10)
        first = next(iter(base))
        base[first]["later_route"] = 123
        self.assertEqual(d.choices(self.book, base), choice)
        for i in range(6):
            alt = copy.deepcopy(base)
            if i == 0:
                alt.pop(first)
            if i == 1:
                alt[first]["map"]["ideal"]["period_fs"] += 1
            if i == 2:
                alt[first]["fpga"]["method"] = "unexpected"
            if i == 3:
                alt[first]["map"]["ideal"]["setup_slack_fs"].pop()
            if i == 4:
                alt[first]["identities"]["order"] = "wrong"
            if i == 5:
                alt[first]["fpga"]["seed_29_ps"] = 18000
            with self.assertRaises(ValueError):
                d.choices(self.book, alt)

    def test_bad_manifest(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "fake.json"
            path.write_text("{}")
            with (
                patch.multiple(fixture, INSPECTED=path, MAPPED=path),
                self.assertRaises((KeyError, ValueError)),
            ):
                fixture.inputs(self.book)

    def test_interrupted_seed(self):
        ab = [("example", "one"), ("example", "two")]
        w = fixture.journal
        c = f.PROJECT.circuits

        def stub(cmd, folder, log):
            (folder / log).write_text("called")
            if folder.name == "one" and log == "route-29.log":
                raise OSError("stop")

        def run(job):
            folder = c.OUT / job[0] / job[1]
            folder.mkdir(parents=True)
            try:
                for log in w.ACTIONS:
                    c.screen.run([], folder, log)
            except OSError:
                return {"success": False}
            return {"success": True}

        with TemporaryDirectory() as temp, ThreadPoolExecutor(max_workers=2) as pool:
            base = Path(temp)
            with (
                patch.object(f.PROJECT, "OUT", base),
                patch.object(c, "OUT", base / "data"),
                patch.object(c.screen, "run", stub),
            ):
                data = w.preserve(ab, pool, run)
            self.assertEqual([v["success"] for v in data], [False, True])
            for i, j in enumerate(ab):
                ledger = (base / w.status(j)).read_bytes()
                blob = (base / fixture.signals.name(*j)).read_bytes()
                _, files = f.PROJECT.reader.unpack(blob)
                if i:
                    w.check(j, ledger, blob)
                    self.assertEqual(set(files), set(w.ACTIONS))
                    with self.assertRaises(ValueError):
                        w.check(j, ledger, blob + b" ")
                else:
                    with self.assertRaises(ValueError):
                        w.check(j, ledger, blob)
                    self.assertEqual(set(files), set(w.ACTIONS[:3]))
                    actions = json.loads(ledger)["actions"]
                    self.assertEqual(
                        [actions[k] for k in w.ACTIONS],
                        ["returned", "returned", "failed", "pending"],
                    )

    def test_transform(self):
        net = {k: p.transform(SYNTHETIC, "k3x5", k) for k in f.ORDER}
        self.assertEqual(net["base"], SYNTHETIC)
        self.assertEqual(len(set(net.values())), 4)
        self.assertEqual(
            sorted(p.CELL.findall(net["base"])), sorted(p.CELL.findall(net["order"]))
        )
        self.assertEqual(
            sorted(p.CELL.findall(net["names"])), sorted(p.CELL.findall(net["both"]))
        )
        for key, blob in net.items():
            p.verify(SYNTHETIC, "k3x5", key, blob)
            with self.assertRaises(ValueError):
                p.verify(
                    SYNTHETIC, "k3x5", key, blob.replace(".CLK(clk)", ".CLK(rstn)", 1)
                )
        for bad in [
            SYNTHETIC + SYNTHETIC,
            SYNTHETIC.replace("wire _1_;", "wire _0_;"),
            SYNTHETIC.replace("bankZ1", "bankA1"),
            SYNTHETIC.replace("endmodule", "always endmodule"),
        ]:
            with self.assertRaises(ValueError):
                p.transform(bad, "k3x5", "names")


if __name__ == "__main__":
    main()
