"""Mutation and independent packet tests using the actual published kit."""

import copy
import io
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from .. import project
from . import package as p
from . import replay as r


class PairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = p.ARCHIVE.read_bytes()
        with zipfile.ZipFile(io.BytesIO(cls.archive)) as z:
            cls.files = {n.removeprefix(p.NAME + "/"): z.read(n) for n in z.namelist()}

    def unpack(self, changes=None):
        files = {**self.files, **(changes or {})}
        data = p.pack(files) if changes else self.archive
        with tempfile.TemporaryDirectory() as folder:
            return p.check_zip(data, files, Path(folder).resolve())

    def test_restored_designs(self):
        designs, requests, expected = self.unpack()
        self.assertEqual(len(requests), 2 * 1200 * 124 * 6)
        self.assertEqual(len(expected), 259200)
        self.assertEqual(
            r.sha(expected),
            "8f820a7902b873ea21d6b63eafa7cd43a01538e368d3dc2ad1b0ebc899dc81db",
        )
        for i, (original, proposed) in enumerate(designs):
            self.assertEqual(
                original, project.files(r.SLOTS[i])["src/project.v"].encode()
            )
            self.assertNotIn(r.OLD.encode(), proposed)
            names = {
                line.split()[1].split(b"(")[0]
                for line in proposed.splitlines()
                if line.startswith(b"module ")
            }
            self.assertEqual(len(names), 5)
            self.assertTrue(all(n.startswith(r.TOPS[i].encode()) for n in names))

    @unittest.skipUnless(
        shutil.which("yosys"), "requires Yosys for actual flip-flop extraction"
    )
    def test_state_binding_rejects_missing_duplicate_and_clock_changes(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t).resolve()
            (folder / "original.v").write_text(
                project.files(r.SLOTS[0])["src/project.v"]
            )
            r.command(
                [
                    "yosys",
                    "-Q",
                    "-T",
                    "-p",
                    f"read_verilog -DSV_CARRY_LOGIC original.v; proc; flatten {r.OLD}; opt_clean; write_json cells.json",
                ],
                folder,
            )
            parsed = json.loads((folder / "cells.json").read_bytes())["modules"][r.OLD]
        valid = copy.deepcopy(parsed)
        r.expose_state(valid)
        self.assertEqual(len(valid["ports"]["sv_current"]["bits"]), 142)
        self.assertEqual(len(valid["ports"]["sv_next"]["bits"]), 142)
        self.assertFalse(any(c["type"] == "$dff" for c in valid["cells"].values()))
        name = next(k for k, c in parsed["cells"].items() if c["type"] == "$dff")
        for kind in ("missing", "alias", "clock", "edge", "width", "driver"):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                m = copy.deepcopy(parsed)
                if kind == "missing":
                    del m["cells"][name]
                elif kind == "alias":
                    m["netnames"]["q0"]["bits"] = m["netnames"]["q1"]["bits"]
                elif kind == "clock":
                    m["cells"][name]["connections"]["CLK"] = m["ports"]["ena"]["bits"]
                elif kind == "edge":
                    m["cells"][name]["parameters"]["CLK_POLARITY"] = "0"
                elif kind == "driver":
                    m["cells"]["duplicate"] = copy.deepcopy(m["cells"][name])
                else:
                    m["netnames"]["setting"]["bits"].pop()
                r.expose_state(m)

    def test_reference_covers_every_guard_request(self):
        for slot, mode in enumerate(r.SLOTS):
            raw = self.files[f"streams/{mode}.txt"]
            recorded = self.files[f"streams/{mode}.bin"]
            requests = [raw[i : i + 744] for i in range(0, len(raw), 744)]
            self.assertEqual(len(set(requests)), 310)
            self.assertEqual(b"".join(r.reference(slot, q) for q in requests), recorded)
            for i in (0, 3, 13, 14, 68, 69, 70, 123):
                bad = bytearray(requests[0])
                bad[6 * i : 6 * i + 5] = b"00000"
                with self.subTest(slot=slot, i=i), self.assertRaises(ValueError):
                    r.reference(slot, bad)

    def test_historical_bindings_and_decision(self):
        for key, value in (
            ("physical", True),
            ("approved", True),
            ("decision", "GO"),
            ("order", list(reversed(r.SLOTS))),
            ("integrated_views", {}),
            ("evidence", "silicon"),
            ("new_claim", "fabricated"),
        ):
            record = json.loads(self.files["pair.json"])
            record[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.unpack({"pair.json": json.dumps(record).encode()})
        record = json.loads(self.files["pair.json"])
        row = record["sources"][r.SLOTS[0]]
        row["historical_only"]["isolated_markers"] = 0
        with self.assertRaisesRegex(ValueError, "identity"):
            self.unpack({"pair.json": json.dumps(record).encode()})

    def test_manifest_cannot_relabel_modified_sources(self):
        name = r.SLOTS[0] + "/src/project.v"
        changed = self.files[name].replace(b"setting[0]", b"setting[1]", 1)
        self.assertNotEqual(self.files[name], changed)
        record = json.loads(self.files["pair.json"])
        record["files"][name] = r.sha(changed)
        with self.assertRaisesRegex(ValueError, "cannot restore"):
            self.unpack({name: changed, "pair.json": json.dumps(record).encode()})

    def test_name_collision_or_missing_definition(self):
        name = "src/project.v"
        src = project.files(r.SLOTS[1])[name].encode()
        for bad in (
            src + r.TOPS[1].encode(),
            src.replace(b"sv_default", b"sv_unknown"),
            src + b" sv_neural ",
        ):
            with self.assertRaises(ValueError):
                r.rename(bad, 1, name)
        with self.assertRaises(ValueError):
            r.rename(self.files[r.SLOTS[0] + "/" + name], 1, name, reverse=True)

    def test_unlisted_or_missing_files(self):
        with tempfile.TemporaryDirectory() as folder:
            tampered = p.pack({**self.files, "../escape": b"unlisted"})
            with self.assertRaisesRegex(ValueError, "archive inventory"):
                p.check_zip(tampered, self.files, Path(folder).resolve())
            self.assertEqual(list(Path(folder).iterdir()), [])
        record = json.loads(self.files["pair.json"])
        del record["files"]["pair_tb.sv"]
        with self.assertRaisesRegex(ValueError, "file inventory"):
            self.unpack({"pair.json": json.dumps(record).encode()})

    def test_corrupt_trace_or_crossed_reference(self):
        a, b = ("streams/" + name for name in r.SLOTS)
        with self.assertRaisesRegex(ValueError, "changed reference stream"):
            r.validate_stream(0, self.files[a + ".txt"], self.files[b + ".bin"])
        with self.assertRaisesRegex(ValueError, "reply length"):
            r.validate_stream(0, self.files[a + ".txt"], self.files[a + ".bin"][:-1])
        with self.assertRaisesRegex(ValueError, "incomplete slot"):
            r.interleave([self.files[a + ".bin"], self.files[b + ".bin"][:-108]], 108)

    def test_monitor_rejects_an_invisible_edge(self):
        _, _, expected = self.unpack()
        edges = (bytes([1]) * 14 + bytes(54) + bytes([1, 1]) + bytes(54)) * 2400
        r.compare(0, expected, expected, edges)
        disturbed = edges[:70] + b"\x01" + edges[71:]
        with self.assertRaisesRegex(ValueError, "unexpected discrepancy"):
            r.compare(0, expected, expected, disturbed)
        self.assertIn(
            "clock step 70",
            r.compare(5, expected[:864], expected[:864], disturbed[: 8 * 124]),
        )
        with self.assertRaisesRegex(ValueError, "edge shape"):
            r.compare(
                5, expected[:864], expected[:864], disturbed[: 8 * 124 - 1] + b"\x01"
            )
        with self.assertRaisesRegex(ValueError, "samples"):
            r.compare(0, expected[:-1], expected, edges)

    def test_single_bit_error_does_not_pass_as_address_swap(self):
        _, _, expected = self.unpack()
        bad = bytearray(expected[:864])
        bad[486] ^= 1
        observed = (b"\x01" * 14 + bytes(54) + b"\x01" * 2 + bytes(54)) * 8
        with self.assertRaisesRegex(ValueError, "unexpected selector response"):
            r.compare(1, bad, expected[:864], observed)


if __name__ == "__main__":
    unittest.main()
