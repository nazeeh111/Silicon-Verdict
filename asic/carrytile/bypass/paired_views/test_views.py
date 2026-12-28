"""Offline negative controls for the identity map and the raw pin record."""

import json
import tempfile
import unittest
from pathlib import Path

from manufacturing.records import digest, formatted

from ..pair import replay as r
from . import gates, gds, recover, sta, stage


def library(top, leaf, stamp=0, tag=b"ab"):
    date = bytes([stamp]) * 24
    header = b"\x00\x06\x00\x02\x02\x58\x00\x1c\x01\x02" + date
    header += b"\x00\x08\x02\x06ABC\x00\x00\x14\x03\x05" + bytes(16)
    start = b"\x00\x1c\x05\x02" + date
    stop = b"\x00\x04\x07\x00"
    ref = gds.declaration(leaf).replace(b"\x06\x06", b"\x12\x06", 1)
    section = start + gds.declaration(leaf) + b"\x00\x06\x19\x06" + tag + stop
    return header + section + start + gds.declaration(top) + ref + stop + gds.END


class Views(unittest.TestCase):
    def test_shared_structure_collision(self):
        a = library("one", "driver")
        b = library("two", "driver", stamp=1)
        merged, info = gds.merge((a, b), ("one", "two"))
        self.assertEqual(info["structures"], 3)
        self.assertEqual(info["shared"], ["driver"])
        self.assertEqual(gds.parse(merged, ("one", "two")).image(), merged)
        other = library("two", "driver", tag=b"xy")
        with self.assertRaisesRegex(ValueError, "conflicting cell"):
            gds.merge((a, other), ("one", "two"))
        with self.assertRaises(ValueError):
            gds.merge((a, a), ("one", "one"))
        with self.assertRaises(ValueError):
            gds.rename(a, "one", "driver")

    def test_truncation_units_and_names(self):
        a = library("one", "driver")
        b = library("two", "driver")
        for bad in (
            a + b"\x00",
            a[:-1],
            a[:-4],
            b"\x00\x00" + a[2:],
            a.replace(b"driver", b"broken", 1),
        ):
            with self.assertRaises(ValueError):
                gds.parse(bad, ["one"])
        corrupted = bytearray(b)
        corrupted[56] = 17
        with self.assertRaisesRegex(ValueError, "library header"):
            gds.merge((a, bytes(corrupted)), ("one", "two"))
        rename = gds.rename(a, "one", "newname")
        self.assertEqual(gds.rename(rename, "newname", "one"), a)

    def test_export_and_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "review"
            book = json.loads(stage.REPORT.read_bytes())
            slot = book["slots"][0]
            top = slot["name"]
            _doc, net, clock, spef = gates.timed_files(0)
            expected = {f"{top}.v": net, "clock.sdc": clock, "nom.spef": spef}
            stage.write_copy(root, expected, book)
            with self.assertRaisesRegex(ValueError, "fresh directory"):
                stage.write_copy(root, expected, book)
            for name, fault in (
                ("identity.json", formatted(dict(book, fabrication_approval=True))),
                (
                    "identity.json",
                    formatted(dict(book, slots=list(reversed(book["slots"])))),
                ),
                ("nom.spef", spef.replace(r.OLD.encode(), top.encode())),
                (f"{top}.v", gates.timed_files(1)[1]),
                ("clock.sdc", b""),
            ):
                path = root / name
                original = path.read_bytes()
                self.assertNotEqual(fault, original)
                path.write_bytes(fault)
                with self.assertRaisesRegex(ValueError, "different copy"):
                    stage.compare(root, expected, book)
                path.write_bytes(original)
            (root / "clock.sdc").unlink()
            with self.assertRaisesRegex(ValueError, "incomplete copy"):
                stage.compare(root, expected, book)

    def test_internal_name_survives(self):
        for i, top in enumerate(r.TOPS):
            doc, net, sdc, spef = gates.timed_files(i)
            self.assertEqual(doc["mode"], r.SLOTS[i])
            self.assertEqual(net.count(r.OLD.encode()), 16)
            self.assertEqual(spef.count(r.OLD.encode()), 16)
            self.assertIn(b"sg13cmos5l_tielo tt_um_silicon_verdict (", net)
            self.assertIn(b" tt_um_silicon_verdict\n", spef)
            self.assertIn(b"current_design " + top.encode() + b"\n", sdc)
            for mask in (None, 0, 1, 2, 3):
                view = "base" if mask is None else "arithmetic"
                args = (doc["registers"], view)
                script = sta.setup(*args, name=top, mask=mask)
                self.assertEqual(script.count(top), 1)
                self.assertEqual(
                    script.replace(top, r.OLD), sta.setup(*args, name=r.OLD, mask=mask)
                )
        for bad in (
            b"",
            b"module old (clk,\nmodule old (clk,",
            b"module newer (clk,\nmodule old (clk,",
        ):
            with self.assertRaises(ValueError):
                stage.change(bad, "verilog", "old", "newer")

    def test_report_identity(self):
        # Use one archived result with 16 taps and 32 top clock records.
        slot = 0
        top = r.TOPS[slot]
        _, held = sta.audit.load(r.SLOTS[slot], "ff")
        key = "taps_fall.json"
        raw = held[0][key]
        token = b'"cell": "' + r.OLD.encode() + b'"'
        self.assertEqual(raw.count(token), 32)
        expected = raw.replace(token, b'"cell": "' + top.encode() + b'"')
        parent = {key: raw, "pulse.rpt": b"MET"}
        probe = {key: expected, "pulse.rpt": b"MET"}
        self.assertEqual(sta.compare_reports(parent, probe, "model", top), [key])
        self.assertEqual(sta.name_clocks(raw, top), expected)
        self.assertEqual(recover.replacement(raw, top), expected)
        altered = expected.replace(b"0.00000000e+00", b"0.0000000e+00", 1)
        self.assertNotEqual(expected, altered)
        for problem in (
            {key: expected},
            {**probe, "pulse.rpt": b"fail"},
            {**probe, key: raw},
            {**probe, key: altered},
            {**probe, key: expected.replace(top.encode(), r.TOPS[1].encode(), 1)},
            {**probe, key: expected.replace(b'"pin": "clk"', b'"pin": "clk2"', 1)},
            {
                **probe,
                key: expected.replace(b'"instance": ""', b'"instance": "bad"', 1),
            },
            {
                **probe,
                key: expected.replace(b'"cell": "sg13cmos5l_', b'"cell": "new_', 1),
            },
        ):
            with self.assertRaises(ValueError):
                sta.compare_reports(parent, problem, "model", top)
        with self.assertRaisesRegex(ValueError, "top clock"):
            sta.name_clocks(raw.replace(b'"pin": "clk"', b'"pin": "reset"', 1), top)

    def test_preserved_timing_receipt(self):
        body = recover.REPORT.read_bytes()
        self.assertEqual(digest(body), recover.EXPECTED)
        report = json.loads(body)
        self.assertEqual(report["decision"], "HOLD")
        self.assertIs(report["fabrication_approval"], False)
        self.assertEqual(report["identity"], gates.IDENTITY)
        self.assertEqual(report["changed_report_serializations"], 360)
        self.assertEqual(report["tool"], report["parent_tool"])
        self.assertEqual(sum(row["slots"] for row in report["rows"]), 6144)
        self.assertEqual(
            [(x["top"], x["corner"]) for x in report["rows"]],
            [(v, c) for v in r.TOPS for c in ("ff", "tt", "ss")],
        )
        for entry in report["rows"]:
            base = entry["base"]
            self.assertEqual(
                set(base["open_clock_loads"]), {f"clkload{i}/Y" for i in range(14)}
            )
            self.assertEqual(base["fanout_violations"], [])
            self.assertGreater(min(base["hold_slack_fs"], base["setup_slack_fs"]), 0)
            self.assertEqual(
                set(entry["unrestricted_serialization_changes"]),
                {
                    k
                    for k, v in entry["unrestricted"].items()
                    if entry["unrestricted_original"][k] != v
                },
            )
            self.assertEqual(len(entry["unrestricted_serialization_changes"]), 4)
            self.assertEqual(
                [len(v) for v in entry["arithmetic_serialization_changes"].values()],
                [14] * 4,
            )

    def test_clock_fault_not_observable_in_bytes(self):
        samples = gates.read()
        book = json.loads(gates.BOOK.read_bytes())
        self.assertEqual(
            [x["wrong_bytes"] for x in book["tests"]], [0, 64, 32, 32, 2, 0]
        )
        self.assertEqual(book["tests"][-1]["first_edge_difference"], 70)
        self.assertEqual(book["tests"][0]["edges"], 38400)
        # Drop just the extra rising edge in the final planted control.
        where = len(samples) - 8 * r.STEPS + 70
        self.assertEqual(samples[where], 1)
        bad = samples[:where] + b"\0" + samples[where + 1 :]
        with self.assertRaisesRegex(ValueError, "unexpected discrepancy"):
            gates.assess(bad)
