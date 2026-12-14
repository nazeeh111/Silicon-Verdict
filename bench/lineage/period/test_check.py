"""Adverse cases for replay of held-command choices."""

import gzip
import json
import unittest
from unittest.mock import patch

from manufacturing.records import digest, formatted

from .. import receipts
from . import check, replay
from . import model as m


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = replay.lock()[0]["later"]
        cls.manifest = receipts.sources("period")
        with gzip.open(m.ROOT / "later-paths.json.gz") as f:
            cls.raw = json.load(f)
        cls.queries = replay.requests(cls.plan)[2]

    def test_changed_record(self):
        for changed in ("later-periods.json", "later-paths.json"):
            items = dict(self.manifest)
            items["audit/" + changed] = "0" * 64
            with self.assertRaises(ValueError):
                check.audit_paths(self.plan, items, "later")

    def test_record_removal(self):
        items = dict(self.manifest)
        paths = dict(self.raw)
        paths.pop(next(iter(paths)))
        payload = formatted(paths)
        items["audit/later-paths.json"] = digest(payload)
        with (
            patch.object(gzip.GzipFile, "read", return_value=payload),
            self.assertRaisesRegex(ValueError, "unmatched requests"),
        ):
            check.audit_paths(self.plan, items, "later")

    def test_missing_or_wrong_sign(self):
        key, (path, _action, _corner) = next(iter(self.queries.items()))
        content = json.loads(self.raw[key])
        self.assertEqual(check.retime(self.raw[key], path)["status"], "exact")
        pin = content["checks"][0]["source_path"][1]
        pin["sv_transition"] = "^" if pin["sv_transition"] == "v" else "v"
        self.assertEqual(check.retime(json.dumps(content), path)["status"], "divergent")
        self.assertEqual(check.retime('{"checks":[]}', path)["status"], "missing")
        content["checks"] *= 2
        with self.assertRaises(ValueError):
            check.retime(json.dumps(content), path)

    def test_unusable_preserves_planned_count(self):
        choice = self.plan["comparisons"]["sub_graph"]["chosen"]["common"]
        pts = {
            c: [{"status": "exact", "required_fs": 1000000} for _ in range(4)]
            for c in m.CORNERS
        }
        pts["ff"][-1] = {"status": "missing"}
        row = check.verdict(choice, self.plan["controls_fs"], pts)
        self.assertFalse(
            any(row[k] for k in ("usable", "joint", "replay", "either_order"))
        )

    def test_physical_flag(self):
        path = m.ROOT / "later-periods.json"
        items = dict(self.manifest)
        data = json.loads(path.read_bytes())
        data["physical"] = True
        with (
            patch.object(receipts, "read", return_value=data),
            self.assertRaisesRegex(ValueError, "unmatched requests"),
        ):
            check.audit_paths(self.plan, items, "later")


if __name__ == "__main__":
    unittest.main()
