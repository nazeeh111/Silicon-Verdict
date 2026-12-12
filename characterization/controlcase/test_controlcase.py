"""The reference correction must preserve all data results and fail closed."""

import json
import unittest
from copy import deepcopy

from .audit import HERE, audit, base, compact, parity, reports, thresholds


class ControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary, cls.rows = audit()
        cls.refs = json.loads((HERE / "references.json").read_bytes())
        cls.prev = base.audit()

    def test_mask_uniqueness(self):
        masks = [parity(i) for i in (0, 1, 256, 257)]
        self.assertEqual([v.bit_count() for v in masks], [16384] * 4)
        self.assertEqual(sum(masks), (1 << 65536) - 1)
        with self.assertRaises(ValueError):
            parity(2)

    def test_peak_not_best_reference(self):
        s = deepcopy(self.summary)
        s["ceilings_fs"][0]["area"]["conditional"]["ss"] -= 1
        with self.assertRaisesRegex(ValueError, "slowest"):
            thresholds(s, self.refs)

    def test_false_data_choice(self):
        r = deepcopy(self.rows)
        r[0]["delay_direct"] += 1
        with self.assertRaisesRegex(ValueError, "support"):
            compact(self.summary, r, self.prev, self.refs)

    def test_wrong_probe(self):
        v = deepcopy(self.refs["area"])
        k = next(iter(v["reports"]))
        v["reports"][k] = v["reports"][k].replace("ui_in[0]", "ui_in[1]")
        with self.assertRaisesRegex(ValueError, "path"):
            reports(v)

    def test_nonphysical(self):
        for flag in ("authorized", "physical", "prospective"):
            with self.assertRaisesRegex(ValueError, "scope"):
                compact(
                    dict(self.summary, **{flag: True}), self.rows, self.prev, self.refs
                )

    def test_missing_echo_fault(self):
        s = deepcopy(self.summary)
        s["gates"]["delay"]["false_pin"] = "dummy/D"
        with self.assertRaisesRegex(ValueError, "mutation"):
            compact(s, self.rows, self.prev, self.refs)

    def test_file_envelopes_do_not_bound_retimed_reference(self):
        gaps = []
        for bank in self.refs.values():
            timed = reports(bank)
            gaps.extend(a - b for item in timed.values() for a, b in item.values())
        self.assertEqual((len(gaps), min(gaps), max(gaps)), (36, 13619, 232608))


if __name__ == "__main__":
    unittest.main()
