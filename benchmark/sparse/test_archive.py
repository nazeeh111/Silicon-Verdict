"""Keep numbered evidence requests restricted to the four frozen stages."""

import unittest

from scripts import archive_run

from . import choices


class Names(unittest.TestCase):
    def test_numbered_routes(self):
        sha = "286916f9d083c032363b11b45c665cae8e3f66d3"
        prefix = "audit-process-sparse-route"
        for i in range(4):
            name = f"{prefix}{i}-{sha}"
            self.assertTrue(archive_run.audit_name(name, sha))
            self.assertFalse(archive_run.audit_name(name, choices.PRODUCER))
            self.assertEqual(
                archive_run.select(name, "sparse/records/tools.json"),
                "audit/sparse/records/tools.json",
            )
            self.assertIsNone(archive_run.select(name, "sparse/records/results.py"))
        for n in ("4", "00", "10", "-1", "0.0", "0-extra"):
            self.assertFalse(archive_run.audit_name(f"{prefix}{n}-{sha}", sha))
        self.assertTrue(archive_run.audit_name("audit-sparse-map-" + sha, sha))
