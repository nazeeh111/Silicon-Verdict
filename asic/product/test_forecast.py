"""Check order, data gaps and explicit conditions for the larger footprint."""

import unittest
from unittest.mock import patch

from . import forecast


class TestForecast(unittest.TestCase):
    def test_roles(self):
        def pick(a, b):
            return forecast.unit_pair("a", "b", {"a": a, "b": b})

        self.assertEqual(pick(30, 28)["decision"], "second")
        self.assertEqual(pick(27, 28)["difference"], -1)
        self.assertEqual(pick(28, 28)["decision"], "tie")
        self.assertEqual(
            pick(27, None),
            {"first": 27, "second": None, "decision": "unresolved", "difference": None},
        )
        self.assertEqual(pick(None, None)["decision"], "unresolved")

    def test_project(self):
        jobs = forecast.projects()
        self.assertEqual(
            {k for k, v in jobs["mask"].items() if jobs["maskwide"][k] != v},
            {"info.yaml"},
        )
        self.assertIn(b"1x2", jobs["mask"]["info.yaml"])
        forecast.allowed("mask")
        with patch.object(forecast, "FALLBACK", None):
            self.assertRaises(ValueError, forecast.allowed, "maskwide")
        self.assertRaises(ValueError, forecast.allowed, "two")
