"""Refuse plausible swaps before interpreting a changed delay line."""

import unittest

from manufacturing.records import digest

from ..encoded.layout import delivery as older
from . import delivery as d
from . import forecast, hosts, stage


class TestBinding(unittest.TestCase):
    def test_host_receipt(self):
        import json

        doc = json.loads((stage.HERE / hosts.FILE).read_bytes())
        hosts.check(doc)
        doc["maps"]["carrytile-b108"]["net"] = doc["maps"]["carrytile-b112"]["net"]
        with self.assertRaisesRegex(ValueError, "Linux map"):
            hosts.check(doc)

    def test_parents(self):
        for name in forecast.MODES:
            current = stage.files(name)
            record = d.audit_sources(name, current)
            spec = record["files"]
            self.assertEqual(digest(current["test/tb.sv"]), spec["test/tb.sv"])
            wrong = next(k for k in forecast.MODES if k != name)
            with self.assertRaisesRegex(ValueError, "different source"):
                d.audit_sources(name, stage.files(wrong))

    def test_old_record(self):
        doc, net, _, _ = older.package("carrytile-f8")
        self.assertEqual(doc["files"][d.NET], digest(net))
        self.assertNotIn("direct_bypass_stage", doc["registers"])
        with self.assertRaisesRegex(ValueError, "different source"):
            d.audit_sources(
                "carrytile-b108",
                older.recover(
                    (older.BASE / "carrytile-f8/delivery.tar.xz").read_bytes()
                ),
            )

    def test_swap(self):
        name = "carrytile-b108"
        src = stage.files(name)
        with self.assertRaisesRegex(ValueError, "unregistered delivery"):
            d.receipt(
                name, src, {"run": d.RUNS["carrytile-b112"], "sha": d.FREEZE}, "0" * 64
            )
        with self.assertRaisesRegex(ValueError, "packet members"):
            d.public(src)


if __name__ == "__main__":
    unittest.main()
