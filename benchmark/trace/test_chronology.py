"""Exercise the forecast and the worker chronology independently of live services."""

import json
import unittest
from copy import deepcopy

from . import assess, seal


class Chronology(unittest.TestCase):
    def test_time_gate(self):
        source, plan = seal.read()
        entries = json.loads(assess.SUMMARY.read_bytes())
        self.assertEqual(set(entries), set(plan["tasks"]))
        assess.check_times(source, entries, plan)
        self.assertEqual(sum(x["basis"]["records"] for x in entries.values()), 522)
        label = min(entries)
        for name, value in (
            ("start", assess.CONFIRMATION["updated_at"]),
            ("start", assess.PUBLISHED_AT),
            ("run", source["add-24"]["basis"]["run"]),
        ):
            sample = deepcopy(entries)
            sample[label]["basis"][name] = value
            with self.assertRaises(ValueError):
                assess.check_times(source, sample, plan)
        with self.assertRaises(ValueError):
            assess.check_times(source, entries, dict(plan, prescreen="0" * 64))
