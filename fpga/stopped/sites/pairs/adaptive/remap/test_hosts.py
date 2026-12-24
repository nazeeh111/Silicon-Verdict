"""Distinct reroutes must not silently replace one another."""

import unittest

from . import hosts, record


class HostRoutes(unittest.TestCase):
    def setUp(self):
        raw = record.read((record.BASE / "four/experiment.tar.gz").read_bytes())
        self.subset = {k: raw[k] for k in (*record.OBSERVED, "route.json")}
        self.blob = record.archive(self.subset, observations=True)
        self.lines = hosts.lines("four", self.blob)

    def test_macos_cannot_serve_as_linux(self):
        self.assertEqual(record.read(self.blob, observations=True), self.subset)
        with self.assertRaisesRegex(ValueError, "missing member"):
            record.read(self.blob)
        with self.assertRaisesRegex(ValueError, "unexpected Linux route"):
            hosts.restore("four", "\n".join(reversed(self.lines)))

    def test_log_gap(self):
        with self.assertRaisesRegex(ValueError, "missing part"):
            hosts.restore("four", "\n".join(self.lines[1:]))
        with self.assertRaisesRegex(ValueError, "repeated part"):
            hosts.restore("four", "\n".join(self.lines * 2))
        with self.assertRaisesRegex(ValueError, "corrupt part"):
            hosts.restore("four", "\n".join(self.lines[:-1]))
        with self.assertRaisesRegex(ValueError, "bad or repeated"):
            hosts.restore("exchange4", "\n".join(self.lines))
