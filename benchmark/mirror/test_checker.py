"""Break reported decisions while keeping the input frames and bounds intact."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import checker
import score
import test_predict


def fixtures():
    first = checker.doc("before-left")
    groups = checker.first_stage(checker.collation())
    policy = {}
    for j, (t, group) in enumerate(groups.items()):
        for i, m in enumerate(checker.LABELS):
            r = group[m]
            # Deterministic fault-test fixture. Never routed or used to choose a policy.
            left = 1700000 + ((i + j * 3) % 9) * 30000
            right = left + ((j * i + 2) % 7 - 3) * 50000
            for side, n in (("left", left), ("right", right)):
                for k in checker.CORNERS:
                    r[side + "_" + k] = n + {"tt": 0, "ff": -400000, "ss": 600000}[k]
            r["primary_eligible"] = r["fully_qualified"] = 1
            r["target_fs"] = max(left, right)
            r["corrected_fs"] = left + (i * j * 19) % 12 * 30000

        def order(field, g=group):
            return sorted(checker.LABELS, key=lambda arm: g[arm][field])

        policy[t] = {"baseline": order("left_tt"), "learned": order("corrected_fs")}
    return groups, {"left": first, "right": {"decisions": policy}}


class Audit(unittest.TestCase):
    def test_fit(self):
        v, _ = checker.model()
        ref, _, _ = test_predict.independent()
        self.assertLess(max(abs(a - b) for a, b in zip(ref, v, strict=True)), 1e-11)

    def test_table(self):
        frame, frozen = fixtures()
        summary, tables = score.analyze(frame, frozen)
        status = dict.fromkeys(frame, "qualified_model")
        with (
            tempfile.TemporaryDirectory() as scratch,
            patch.object(checker, "R", Path(scratch)),
        ):
            for name, data in tables.items():
                (checker.R / name).write_bytes(data)
            for arm, record in frozen.items():
                (checker.R / f"before-{arm}.json").write_text(json.dumps(record))
            checker.audit_choices(frame, summary, status)
            checker.audit_budgets(frame, summary, status)
            checker.audit_orders(frame, summary["orders"], status)
            summary["orders"]["challenge"]["ticks__depth"]["tie_both"] += 1
            with self.assertRaisesRegex(ValueError, "rank summary"):
                checker.audit_orders(frame, summary["orders"], status)
            summary["contrasts"]["joint_minus_signed"]["mean_pp"] = "6"
            with self.assertRaisesRegex(ValueError, "paired resampling"):
                checker.audit_choices(frame, summary, status)
            cert = checker.doc("certificates")
            selected = cert[next(iter(frame))]["priority"]["baseline"][-1]
            selected["certificate"]["upper_fs"] += 1
            (checker.R / "certificates.json").write_text(json.dumps(cert))
            with self.assertRaisesRegex(ValueError, "bad proof"):
                checker.audit_budgets(frame, summary, status)


if __name__ == "__main__":
    unittest.main()
