"""Check new intake code against the previous archived layouts and fault cases."""

import json
import unittest
import zlib
from copy import deepcopy

from .. import audit as prior
from . import admit


class Intake(unittest.TestCase):
    def setUp(self):
        self.data = {
            "choices": admit.place.REVISION,
            "physical": False,
            "approved": False,
            "attempts": {"a": ["101"], "b": ["102"]},
            "batches": {
                k: {
                    "run": str(101 + i),
                    "commit": str(i + 1) * 40,
                    "manifest_sha256": str(i + 2) * 64,
                    "revision": str(i + 3) * 40,
                    "committed_at": "2026-12-27T08:12:46Z",
                }
                for i, k in enumerate("ab")
            },
        }

    def test_history(self):
        pins = admit.inventory(self.data, ["a", "b"])
        with self.assertRaisesRegex(ValueError, "additional attempt"):
            admit.inventory(
                {**self.data, "attempts": {"a": ["99", "101"], "b": ["102"]}},
                ["a", "b"],
            )
        bad = deepcopy(self.data)
        bad["batches"]["b"]["commit"] = pins["a"]["commit"]
        with self.assertRaisesRegex(ValueError, "reused batch"):
            admit.inventory(bad, ["a", "b"])
        with self.assertRaisesRegex(ValueError, "missing attempt"):
            admit.inventory(self.data, ["a"])
        pins["a"]["committed_at"] = admit.DECIDED
        with self.assertRaisesRegex(ValueError, "must follow"):
            admit.spec("a", pins["a"], {})

    def test_scope(self):
        for key in ("physical", "approved"):
            with self.assertRaisesRegex(ValueError, "identity"):
                admit.inventory({**self.data, key: True}, ["a", "b"])

    def test_real_replay(self):
        folder = admit.HERE.parent / "remaining"
        archived = json.loads(
            zlib.decompress((folder / "records/a.json.z").read_bytes())
        )
        before = prior.report(folder, "abc")
        after = archived["results"]
        self.assertEqual(len(after), 40)
        for job, row in after.items():
            admit.routed_entry(row, before[job])
        first = next(iter(after))
        broken = deepcopy(after[first])
        broken["sides"]["right"]["domain"]["words"] -= 1
        with self.assertRaises(ValueError):
            admit.routed_entry(broken, before[first])
        broken = deepcopy(after[first])
        broken["sides"]["right"]["issues"].append("antenna")
        with self.assertRaises(ValueError):
            admit.routed_entry(broken, before[first])


if __name__ == "__main__":
    unittest.main()
