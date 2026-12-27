"""E-series plan, mutation and full capture tests, with no equipment access."""

import tempfile
import unittest
from collections import Counter
from pathlib import Path

from asic.carrytile.bypass import corpus, population
from bench.model import digest

from . import analysis, collect, fixture, selector
from . import protocol as p


def scans(plan, event):
    case = plan["predictions"]["cases"].get(str(event[1]))
    before, after = selector.answers(plan["config"]["layout"], case, event[2])
    return before + before[::-1] + after + after[::-1]


def changed(data, index, mask):
    # Leave the two scan directions in agreement. A duplicate-read check
    # alone cannot catch a consistent but incorrect register.
    out = bytearray(data)
    out[index] ^= mask
    out[54 * (index // 54) + 53 - index % 54] ^= mask
    return bytes(out)


class Selector(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = fixture.settings(selector.MODES[0], energy=True, sample_count=0)
        cls.plan = p.plan(cls.cfg)

    def test_endpoint_and_sign(self):
        for i, mode in enumerate(selector.MODES):
            for corner in ("tt", "ff", "ss"):
                cfg = {**self.cfg, "layout": mode, "corner": corner, "sample_count": 64}
                book = selector.forecasts(cfg)
                cases = list(book["cases"].values())
                for n, case in enumerate(cases[:2]):
                    self.assertEqual(case["shortfall_fs"], 0)
                    self.assertEqual(case["carry"], n)
                    self.assertEqual(case["eligibility"], "visible")
                    t = case["lanes"]
                    self.assertEqual([r["lane"] for r in t], [0, 1])
                    self.assertEqual(
                        [r["target_bits"] for r in t], [[31 if i else 29], [31]]
                    )
                    group = population.sources()[mode, corner, n, "arithmetic-0"]
                    peaks = [max(z.fs for z in lane) for lane in group]
                    self.assertEqual(case["gap_fs"], peaks[i] - peaks[1 - i])
                    for lane, index in enumerate(t):
                        position = index["nominated"]
                        levels = []
                        for arm in selector.ARMS:
                            command = selector.command(case, arm)
                            pre, post = p.tile_capture.banks(corpus.scans(command))
                            address = lane * 4 + position // 8
                            levels.append(
                                ((pre[address] ^ post[address]) >> (position % 8)) & 1
                            )
                        self.assertEqual(levels, [1, 0, 1, 0, 1, 0])
                for case, (a, q, c) in zip(
                    cases[2:], population.inputs(64), strict=True
                ):
                    self.assertEqual((case["a"], case["q"], case["carry"]), (a, q, c))
                    if case["eligibility"] != "visible":
                        self.assertIsNone(case["ordinal"])
                self.assertEqual(
                    set(Counter(z["eligibility"] for z in cases[2:])),
                    {"unranked", "hidden", "visible"},
                )

    def test_balance_and_programs(self):
        rows = self.plan["events"]
        self.assertEqual(len(rows), 130)
        samples = [row for row in rows if row[0] == "sample"]
        a, b = [[e[1:3] + [e[-1]] for e in samples if e[3] == rep] for rep in (0, 1)]
        self.assertEqual(a, b[::-1])
        self.assertEqual(len(set(map(tuple, a))), 48)
        for e in rows:
            if e[0] in ("before", "after"):
                continue
            op = p.action(e, self.plan)
            commands = op["steps"].splitlines()
            self.assertEqual(len(commands), 124)
            self.assertEqual(sum(int(k[0]) & 1 for k in commands), 16)
            self.assertEqual(commands[68:70], ["3c1ad"] * 2)
            if e[1] is not None and e[2] == "addition":
                with self.assertRaises(ValueError):
                    p.action(e)
        with self.assertRaisesRegex(ValueError, "even"):
            p.plan({**self.cfg, "repeats": 3})
        for bad in (
            {"preload_comparison": p.COMPLEMENT},
            {"sample_count": True},
            {"sample_count": 4097},
            {"sample_count": 4096},
            {"source": p.DECLARED},
        ):
            with self.assertRaises(ValueError):
                p.plan({**self.cfg, **bad})

    def test_identity_and_version(self):
        left, right = self.plan["events"][1:3]
        raw = scans(self.plan, left)
        before, after = p.tile_capture.banks(raw)
        self.assertEqual(before[26], 0xE1)
        self.assertEqual(after[26], 0xE4)
        self.assertEqual(after[:8], b"\xff" * 4 + bytes(4))
        swapped = bytearray(raw)
        wrong = scans(self.plan, right)
        for j in [*range(54, 62), *range(100, 108)]:
            swapped[j] = wrong[j]
        with self.assertRaisesRegex(ValueError, "challenge"):
            selector.observe(bytes(swapped), left, self.plan)
        with self.assertRaisesRegex(ValueError, "preload"):
            selector.observe(changed(raw, 26, 0x30), left, self.plan)
        with self.assertRaisesRegex(ValueError, "status"):
            selector.observe(changed(raw, 54 + 26, 0x30), left, self.plan)
        for offset in range(4):
            # Broadcast zero on both lanes. This looks correct at lane 1.
            raw = changed(raw, 54 + offset, 255)
        with self.assertRaisesRegex(ValueError, "challenge"):
            selector.observe(raw, left, self.plan)

    def test_identifies_method_order_independently_of_polarity(self):
        other = p.plan({**self.cfg, "layout": selector.MODES[1]})
        for left, right in zip(
            self.plan["events"][3:5], other["events"][3:5], strict=True
        ):
            self.assertIn(left[2], selector.ENABLE)
            self.assertEqual(
                p.action(left, self.plan)["steps"], p.action(right, other)["steps"]
            )
            correct = scans(self.plan, left)
            self.assertNotEqual(correct, scans(other, right))
            selector.observe(correct, left, self.plan)
            with self.assertRaisesRegex(ValueError, "challenge"):
                selector.observe(correct, right, other)

    def test_masked_endpoint_and_held_control(self):
        first = selector.FIRST
        for arm in selector.ARMS:
            event = ["sample", first, arm, 0, 40000]
            raw = changed(scans(self.plan, event), 57, 32)
            if arm.endswith("_held"):
                with self.assertRaisesRegex(ValueError, "held"):
                    selector.observe(raw, event, self.plan)
            else:
                result = selector.observe(raw, event, self.plan)
                self.assertEqual(result["target_failed"], [True, False])
                self.assertEqual(result["word_xor"], [1 << 29, 0])

    def test_no_relabel_and_immutable(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "trial.json"
            plan = p.plan(self.cfg)
            plan["predictions"]["cases"][str(selector.FIRST)]["gap_fs"] = 0
            p.write(path, p.canonical(plan))
            with self.assertRaisesRegex(ValueError, "pretest"):
                p.open_plan(path, digest(path.read_bytes()))
        with self.assertRaisesRegex(ValueError, "fixture"):
            fixture.Fixture({**self.plan, "config": {**self.cfg, "source": p.DECLARED}})

    def test_complete_rehearsal(self):
        for i, name in enumerate(selector.MODES):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp) / "trial"
                cfg = fixture.settings(name, energy=not i, sample_count=1)
                stamp, receipt = fixture.run(dest, cfg)
                plan, rows = collect.replay(
                    dest / "plan.json", stamp, dest / "raw", receipt
                )
                result = analysis.summarize(plan, rows)
                self.assertEqual(len(rows), 190)
                self.assertEqual(result["source"], p.SIM)
                self.assertFalse(
                    result["physical_claim"]
                    or result["device_verified"]
                    or result["approved"]
                )
                self.assertEqual(result["decision"], "HOLD")
                counts = result["counts"]
                self.assertEqual(counts["reference"], {"unresolved": 1})
                self.assertEqual(
                    counts["targeted"],
                    {"agreement": 2} if i else {"no_choice": 1, "reversal": 1},
                )
                case = result["cases"][str(selector.FIRST + 1)]
                selected = case["endpoints"]["selected"]
                self.assertEqual(
                    selected["first_minus_second_ps"],
                    [4920, 21080] if i else [-21080, -4920],
                )
                self.assertEqual(selected["penalty_ps"], [0, 0] if i else [4920, 21080])
                self.assertIsNone(case["endpoints"]["masked_selected"]["penalty_ps"])
                if i:
                    self.assertIsNone(case["rail"]["addition"])
                else:
                    rail = case["rail"]["addition"]
                    self.assertFalse(rail["lane_attribution"])
                    self.assertAlmostEqual(
                        rail["levels"][0]["mean_active_minus_held_pj"], 2.2165
                    )
                with self.assertRaises(FileExistsError):
                    fixture.run(dest, cfg)


if __name__ == "__main__":
    unittest.main()
