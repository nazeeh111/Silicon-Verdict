"""Test the recorder against locked E reports before consuming F timings."""

import lzma
import unittest
from fractions import Fraction

from manufacturing.records import digest

from ...bypass import direction_audit as old
from ...bypass import directional as query
from . import capture as c
from . import delivery as d
from . import forecast as f
from . import stage


class Reports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mode = "carrytile-matched"
        cls.doc = query.package(cls.mode)[0]
        cls.tool, cls.streams = old.load(cls.mode, "tt")
        cls.census = cls.doc["registers"]

    def test_all_controls_distinct_with_no_constraint_relaxation(self):
        commands = c.commands(self.doc)
        self.assertEqual(len(set(commands.values())), 21)
        for code in range(16):
            script = c.program(self.census, "arithmetic", code)
            for lane in range(2):
                for start, index, negative in ((100, lane + 2, 1), (102, lane, 0)):
                    register = self.census["state"][start + lane]
                    selected = ((code >> index) & 1) ^ negative
                    pin = c.timing.names([register], "/Q")
                    self.assertEqual(
                        script.splitlines().count(
                            f"set_case_analysis {selected} {pin}"
                        ),
                        1,
                    )
            self.assertEqual(script.count("report_checks "), 14)
            self.assertNotIn("set_false_path", script)
            if code < 4:
                self.assertEqual(
                    script, query.script(self.census, "arithmetic", mask=code)
                )
        for code in (-1, 16, True):
            with self.assertRaises(ValueError):
                c.program(self.census, "arithmetic", code)

    def test_compression_with_real_polarity_tables(self):
        table = {}
        payloads = {}
        for view, mask in c.VIEWS:
            row = {}
            for name in sorted(c.outputs(view)):
                # Exercise empty files alongside full-size raw OpenSTA reports.
                raw = self.streams[mask % 4].get(name, b"")
                row[name] = digest(raw)
                payloads[row[name]] = raw
            table[c.name(view, mask)] = row
        blob = c.encode(payloads)
        got = c.decode(table, blob)
        self.assertEqual(got["arithmetic", 0], self.streams[0])
        self.assertEqual(got["base", 0]["setup.rpt"], b"")
        with self.assertRaises(ValueError):
            c.decode(table, blob + lzma.compress(b""))
        key = "lane_0_rise_fall.json"
        table["arithmetic-0"].pop(key)
        with self.assertRaises(ValueError):
            c.decode(table, blob)

    def test_selected_knowledge_is_frozen(self):
        self.assertEqual(digest(stage.LOCK.read_bytes()), d.PROJECTS)
        self.assertEqual(self.tool, old.TOOL)
        self.assertEqual(
            set(f.recorded()["predictions"]),
            {m + "/" + t for m in f.ORDERS for t in f.CORNERS},
        )
        self.assertEqual(Fraction(f.recorded()["coefficient"]), 0)

    def test_packet_exact_and_bounded(self):
        contents = {name: name.encode("ascii") for name in d.inventory()}
        raw = d.archive(contents)
        self.assertEqual(d.recover(raw), contents)
        with self.assertRaises(ValueError):
            d.recover(raw + raw)
        with self.assertRaises(ValueError):
            d.archive({**contents, "extra": b"not a member"})
        with self.assertRaises(ValueError):
            d.archive({k: v for k, v in contents.items() if k != d.SPEF})


if __name__ == "__main__":
    unittest.main()
