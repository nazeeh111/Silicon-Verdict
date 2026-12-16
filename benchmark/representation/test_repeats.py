"""Exercise matched repeats on deliberately altered diagnostics."""

import copy
import unittest

import repeats as rp


def template():
    return {
        "id": {
            "snapshot": "a",
            "issues": [],
            "routed": {
                "flags": ["ok", "reported"],
                "views": {
                    c: {"period_fs": 1400000, "hold": [1, 4, 7]}
                    for c in ("tt", "ff", "ss")
                },
            },
        }
    }


class Controls(unittest.TestCase):
    def test_timestamp_only(self):
        older = template()
        newer = template()
        newer["id"]["snapshot"] = "b"
        summary = rp.compare(older, newer)
        self.assertTrue(summary["exact_parsed_match"])
        self.assertEqual(summary["equal_envelopes"], 0)
        self.assertEqual(summary["matched"], 1)
        self.assertEqual(summary["different_fields"], {})

    def test_changed_time(self):
        original = template()
        new = copy.deepcopy(original)
        new["id"]["routed"]["views"]["ss"]["period_fs"] -= 1
        new["id"]["routed"]["views"]["ff"]["hold"][2] = -9
        new["id"]["issues"].append("ff_hold")
        new["id"]["routed"]["flags"].pop()
        summary = rp.compare(original, new)
        self.assertFalse(summary["exact_parsed_match"])
        self.assertEqual(
            summary["max_absolute_period_difference_fs"], {"tt": 0, "ss": 1, "ff": 0}
        )
        self.assertEqual(
            summary["different_fields"],
            {
                "/routed/views/ss/period_fs": 1,
                "/routed/views/ff/hold/2": 1,
                "/issues/0": 1,
                "/routed/flags/1": 1,
            },
        )
        self.assertEqual(summary["different_periods"], {"id/ss": [1400000, 1399999]})
        self.assertEqual(summary["eligibility_changes"], ["id"])

    def test_failure(self):
        out = rp.compare(
            template(), {"id": {"snapshot": "a", "failure": "interrupted"}}
        )
        self.assertFalse(out["exact_parsed_match"])
        self.assertEqual(out["missing"], ["id"])
        self.assertEqual(out["matched"], 0)
        self.assertIsNone(out["max_absolute_period_difference_fs"]["tt"])
        with self.assertRaisesRegex(ValueError, "unmatched"):
            rp.compare(template(), {})

    def test_type_substitution(self):
        self.assertEqual(rp.changed({"eligible": True}, {"eligible": 1}), ["/eligible"])


if __name__ == "__main__":
    unittest.main()
