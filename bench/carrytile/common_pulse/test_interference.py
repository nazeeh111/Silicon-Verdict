"""Out-of-panel regression controls using a separate synthetic acquisition."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from .. import fixture, protocol, selector
from . import replay


class Interference(unittest.TestCase):
    def test_actual_hidden_write_and_mixed_repeat(self):
        # Extend only this control past the registered one-reference fixture.
        # Introduce a consistent wrong word on one repeat before the simulator
        # scans both directions. The receipt chain must still be intact.
        def fault(plan, event):
            before, after, current = original(plan, event)
            if event == ["sample", 10001, "addition", 1, 50000]:
                item = plan["predictions"]["cases"]["10001"]["lanes"][0]
                bit, = item["target_bits"]
                value = bytearray(after)
                value[bit // 8] ^= 1 << (bit % 8)
                after = bytes(value)
                changed.append(event)
            return before, after, current

        original = selector.artificial
        base = Path(__file__).resolve().parents[3] / "build" / "common-pulse"
        base.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=base, ignore_cleanup_errors=True) as path:
            folder = Path(path) / "mixed"
            config = fixture.settings(protocol.SELECTOR_MODES[0], energy=False, sample_count=3)
            config["sweep_ps"] = [40000, 50000, 60000]
            changed = []
            with patch.object(selector, "artificial", side_effect=fault):
                plan_digest, receipt = fixture.run(folder, config)
            self.assertEqual(len(changed), 1)
            results = replay.assess(folder / "plan.json", plan_digest, folder / "raw", receipt)
            self.assertEqual(results["events"], 250)
            outcomes = results["cases"]
            self.assertEqual(outcomes["10001"]["original_status"]["default"], "mixed_repeats")
            self.assertIsNone(outcomes["10001"]["perturbation_fs"])
            self.assertEqual(outcomes["10002"]["eligibility"], "unranked")
            self.assertEqual(outcomes["10004"]["eligibility"], "hidden")
            self.assertIsNone(outcomes["10004"]["perturbation_fs"])
            self.assertEqual(outcomes["10000"]["perturbation_fs"]["0"]["shared"]["order"], -1)
            self.assertFalse(results["physical_claim"])

    def test_only_one_lane_exposed(self):
        for layout in protocol.SELECTOR_MODES:
            cfg = fixture.settings(layout, energy=False, sample_count=9)
            case = selector.forecasts(cfg)["cases"]["10010"]
            self.assertEqual(case["eligibility"], "hidden")
            self.assertEqual([len(t["target_bits"]) for t in case["lanes"]], [0, 1])
            self.assertIsNone(case["ordinal"])

    def test_physical_lane_identity(self):
        # At 50 ns the planted 44 ns lane passes in both assignments. Swapping
        # the arithmetic implementations reverses only the named winner.
        from .. import collect
        for mode in protocol.SELECTOR_MODES:
            cfg = fixture.settings(mode, energy=False, sample_count=1)
            cfg["sweep_ps"] = [40000, 50000, 60000]
            plan = protocol.plan(cfg)
            event = ["sample", 10001, "addition", 0, 50000]
            self.assertIn(event, plan["events"])
            raw = fixture.make_trace(cfg, event, plan)
            row = collect.observe(event, plan, raw)
            self.assertEqual(row["target_failed"], [False, True])
            direct = plan["predictions"]["cases"]["10001"]["lanes"][0]["method"]
            self.assertEqual(direct, "default" if mode == "carrytile-matched" else "neural")
