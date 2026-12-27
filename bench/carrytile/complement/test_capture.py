"""Bind both inputs to archived gates and check false passes in the fixture."""

import json
import unittest
import zlib
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from bench.model import digest

from .. import analysis, collect, fixture, paired, scope
from .. import protocol as p
from . import capture, vectors

ROOT = Path(__file__).resolve().parent
PLAN = "27141bfe79122540f4d8d5a0a37f9f2f9f1092a4805a91dbb8c0c9f437c0d07c"
BODY = "d304133893a9f65f71a277fd88faefd7e0427ab433b2983a03d66b550dca51ee"


def config(**kw):
    return {**fixture.settings(), "preload_comparison": p.COMPLEMENT, **kw}


class Complement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = p.plan(config())

    def test_old_and_new(self):
        plain = p.plan(fixture.settings())
        triple = p.plan(config(preload_comparison=paired.SETTING))
        for data, size, fingerprint in (
            (
                plain,
                202,
                "bcad66193568134d2b661e7fc6407d1b3f0fd53b702259ff57a3e4d5375d3f60",
            ),
            (
                triple,
                602,
                "6ee2dfeb469e10e589ed5735f1dd43f9ebfdedbcac513c3155a20b2edfef5e31",
            ),
            (self.plan, 402, PLAN),
        ):
            self.assertEqual(len(data["events"]), size)
            self.assertEqual(digest(p.canonical(data)), fingerprint)
        self.assertEqual(len(self.plan["procedure"]), 40)
        for changes in (
            {"repeats": 3},
            {"preload_comparison": "pair"},
            {"source": p.DECLARED},
        ):
            with self.assertRaises(ValueError):
                p.plan(config(**changes))

    def test_exposure_and_order(self):
        groups = defaultdict(list)
        samples = [event for event in self.plan["events"] if event[0] == "sample"]
        for a, b in zip(samples[::2], samples[1::2], strict=True):
            (ia, xa), (ib, xb) = map(p.trial, (a, b))
            self.assertEqual((ia, a[3:]), (ib, b[3:]))
            self.assertEqual({xa, xb}, set(capture.ARMS))
            groups[ia, a[4]].append(xa)
        self.assertEqual(len(groups), 80)
        for block in groups.values():
            self.assertCountEqual(block, capture.ARMS)
        for variants in self.plan["comparison"]["cases"].values():
            first, last = variants.values()
            for field in ("a", "q"):
                self.assertEqual(first[field] ^ last[field], 2**32 - 1)
        for name in ("first", "second"):
            event = ["sample", 253, name + ".addition", 0, 40000]
            text = p.action(event)["steps"]
            self.assertEqual(
                digest(text.encode()), self.plan["procedure"][name + ".253"]
            )

    def test_archived_gates(self):
        body = json.loads((ROOT / "frozen.json").read_bytes())
        expected = body["files"]["banks.bin"]["sha256"]
        raw = zlib.decompress(
            (ROOT / "records/readouts" / (expected + ".z")).read_bytes()
        )
        self.assertEqual(digest(raw), expected)
        self.assertEqual(len(raw), vectors.CLEAN)
        forecasts = p.estimates("carrytile", "tt", p.select(194))["cases"]
        for n in range(vectors.ORDERS):
            arm, index = divmod(n, 792)
            case = 4 * (index // 4) + 1
            branch = next(k for k, v in p.controls(case).items() if v == index)
            event = ["guard", case, capture.ARMS[arm] + "." + branch, 0, 125000]
            s = raw[108 * n : 108 * (n + 1)]
            row = scope.digital(s, event, forecasts[str(case)])
            self.assertEqual(row["word_xor"], [0, 0])
        event = ["guard", 253, "second.addition", 0, 125000]
        with self.assertRaisesRegex(ValueError, "preload"):
            scope.digital(raw[253 * 108 : 254 * 108], event, forecasts["253"])

    def test_chronology(self):
        plan = deepcopy(self.plan)
        plan["events"][41:43] = reversed(plan["events"][41:43])
        with self.assertRaisesRegex(ValueError, "different complementary plan"):
            capture.summarize(plan, [])

    def test_no_energy(self):
        cfg = {**fixture.settings(energy=False), "preload_comparison": p.COMPLEMENT}
        event = ["sample", 253, "first.addition", 0, 40000]
        trace = fixture.make_trace(cfg, event)
        row = collect.observe(event, {**self.plan, "config": cfg}, trace)
        self.assertIsNone(row["rail_pj"])
        self.assertEqual(row["target_failed"], [True, True])

    def test_replay(self):
        with TemporaryDirectory() as d:
            root = Path(d) / "test"
            stamp, receipt = fixture.run(root, config())
            self.assertEqual(stamp, PLAN)
            self.assertEqual(
                receipt,
                "64a13f95d916b099cc08543ed60148ffd1a3832befabf89a4d5a34c458446af2",
            )
            plan, rows = collect.replay(
                root / "plan.json", stamp, root / "raw", receipt
            )
            report = analysis.summarize(plan, rows)
            self.assertEqual(digest(p.canonical(report)), BODY)
            self.assertEqual(
                report["retention"],
                {
                    "positions": 20,
                    "aliased": 160,
                    "exposed": 160,
                    "aliased_errors": 0,
                    "exposed_errors": 32,
                },
            )
            self.assertFalse(report["physical_claim"])
            self.assertFalse(report["device_verified"])
            self.assertFalse(report["approved"])
            self.assertEqual(report["decision"], "HOLD")
            pairs = report["contrasts"]["253"]
            readout = pairs["by_bit"]["neural"]["addition.31"]
            self.assertEqual(readout["first"]["mismatches"], 6)
            self.assertEqual(readout["second"]["mismatches"], 0)
            self.assertFalse(pairs["rail"]["addition"]["lane_attribution"])
            endpoint = report["policies"]["second"]["253"]["endpoints"]["selected"]
            self.assertEqual(endpoint["visibility"], "retention_alias")
            self.assertEqual(endpoint["qualified_decision"], "unresolved")
            with self.assertRaises(FileExistsError):
                fixture.run(root, config())
            with self.assertRaisesRegex(ValueError, "completion digest"):
                collect.replay(root / "plan.json", stamp, root / "raw", "0" * 64)
            q = root / "raw/000004.json"
            q.write_bytes(q.read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "mismatched data"):
                collect.replay(root / "plan.json", stamp, root / "raw", receipt)


if __name__ == "__main__":
    unittest.main()
