"""Exercise the original timing archive, held-bit controls and an unrelated pin map."""

import dataclasses
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from . import demonstrate as pins
from . import opensta as reader
from . import raw_case, sheets
from .fixture import make_example
from .records import Grid, Protocol, parse

HERE = Path(__file__).resolve().parent


class Reports(unittest.TestCase):
    def test_project_map_and_stale_sidecar(self):
        with tempfile.TemporaryDirectory(prefix="clockplan-import-") as tmp:
            folder = Path(tmp)

            def invoke(*argv, status=0):
                out = subprocess.run(
                    [sys.executable, "-B", "-m", "clockplan", *argv],
                    cwd=HERE.parent,
                    capture_output=True,
                    timeout=300,
                    check=False,
                )
                self.assertEqual(status, out.returncode, out.stderr[:260])
                return out.stdout

            study = folder / "study"
            result = folder / "run"
            invoke("--example-map", study)
            invoke("--example-map", study, status=2)
            source = study / "map.csv"
            cmd = ["--sta-map", source]
            self.assertIn(b"770 ps", invoke(*cmd, "--budget", "1", "--out", result))
            summary = json.loads((result / "plan.json").read_bytes())
            self.assertEqual(len(summary["timing_import"]["reports"]), 7)
            self.assertEqual(summary["timing_import"]["rows"], 3)
            self.assertIn(
                b"verified every output byte", invoke(*cmd, "--verify", result)
            )
            other = study / "scan.rpt"
            other.write_bytes(other.read_bytes() + b"\n")
            self.assertIn(b"770 ps", invoke(*cmd))
            invoke(*cmd, "--verify", result, status=2)
            self.assertEqual(
                {p.name for p in result.iterdir()},
                {"pins.csv", "cases.csv", "index.html", "plan.json"},
            )

    def test_raw_case(self):
        saved = (HERE / "raw-case.json").read_bytes()
        fresh = raw_case.rebuild()
        self.assertEqual(sheets.packed(fresh), saved)
        self.assertEqual(fresh["settings_fs"], [44815000, 45202000])
        self.assertEqual(fresh["error_limit_fs"], 26802)

    def test_stock_like_companion(self):
        manifest, files = make_example()
        raw, receipt = reader.convert(manifest, files.__getitem__)
        self.assertEqual((receipt["rows"], receipt["cases"]), (3, 1))
        self.assertEqual(len(receipt["reports"]), 7)
        (case,) = parse(raw)
        byname = {x.lane: x for x in case.runs[0].lanes}
        self.assertEqual(
            [byname[key].setup for key in ("lsb", "carry", "scan")],
            [615000, 848000, 693000],
        )
        p = Protocol(Grid())
        s, _, _ = sheets.generate(raw, p, 1)
        self.assertEqual(s["requests_fs"], [770000])
        self.assertEqual(s["fraction"], "1")

    def test_report_identity(self):
        table, files = make_example()
        for key, value in [
            ("path_type", "min"),
            ("type", "unconstrained"),
            ("target_clock", "other"),
            ("target_clock_edge", "fall"),
            ("multi_cycle_path", 2),
            ("path_margin", 0),
            ("path_delay", 7),
            ("endpoint", "other/D"),
            ("data_arrival_time", 0),
            ("slack", 0),
            ("slack", True),
            ("crpr", 3e-12),
            ("margin", 41e-12),
        ]:
            item = json.loads(files["lsb.json"])
            item["checks"][0][key] = value
            edits = files | {"lsb.json": json.dumps(item).encode()}
            with self.subTest(key=key), self.assertRaises(ValueError):
                reader.convert(table, edits.__getitem__)
        for old, new in [
            (b"1000", b"999"),
            (b"40,", b"45,"),
            (b"drive", b"drive2"),
            (b"src/Q", b"src2/Q"),
            (b"lsb/D", b"carry/D"),
            (b"lsb.json,1,", b"lsb.json,2,"),
            (b"early.json,1", b"early.json,2"),
            (b"lsb.rpt", b""),
            (b"lsb.json", b"../lsb.json"),
            (b"fall,", b"rise,"),
        ]:
            self.assertIn(old, table)
            with self.subTest(old=old), self.assertRaises(ValueError):
                reader.convert(table.replace(old, new), files.__getitem__)
        for data in [b'{"checks":[],"checks":[]}', b'{"checks":[NaN]}']:
            with self.assertRaises(ValueError):
                reader.convert(table, (files | {"lsb.json": data}).__getitem__)
        for raw in [
            b"",
            files["lsb.rpt"] * 2,
            files["lsb.rpt"].replace(b"sum/b0/Y", b"sum/b1/Y"),
            files["lsb.rpt"].replace(b"^ lsb/D", b"v lsb/D"),
            files["lsb.rpt"].replace(b"0.28399999", b"0.48399999"),
            files["lsb.rpt"].replace(b"0.06600000", b"0.07600000"),
        ]:
            self.assertNotEqual(raw, files["lsb.rpt"])
            with self.assertRaises(ValueError):
                reader.convert(table, (files | {"lsb.rpt": raw}).__getitem__)

    def test_hold_floor_and_incomplete_reports(self):
        raw, items = make_example()
        check = json.loads(items["early.json"])
        row = check["checks"][0]
        t = reader.single(79.9999e-12)
        row["source_path"][-1]["arrival"] = row["data_arrival_time"] = t
        row["slack"] = reader.single(t - reader.single(row["required_time"]))
        items["early.json"] = json.dumps(check).encode()
        data, _ = reader.convert(raw, items.__getitem__)
        self.assertEqual(parse(data)[0].runs[0].lanes[0].hold, -1)
        self.assertFalse(
            sheets.generate(data, Protocol(Grid(), setup_only=True))[0]["covered_cases"]
        )
        missing = raw.replace(b"early.json,1,", b",,")
        data, _ = reader.convert(missing, items.__getitem__)
        self.assertEqual(sheets.generate(data, Protocol(Grid()))[0]["covered_cases"], 0)
        self.assertEqual(
            sheets.generate(data, Protocol(Grid(), setup_only=True))[0][
                "covered_cases"
            ],
            1,
        )

    def test_cli(self):
        raw, files = make_example()
        with tempfile.TemporaryDirectory(prefix="clockplan-fixture-") as d:
            root = Path(d)
            for k, v in (files | {"map.csv": raw}).items():
                (root / k).write_bytes(v)

            def invoke(*args, status=0):
                r = subprocess.run(
                    [sys.executable, "-B", str(HERE / "opensta.py"), "map.csv", *args],
                    cwd=root,
                    capture_output=True,
                    check=False,
                    timeout=240,
                )
                self.assertEqual(r.returncode, status, r.stderr[:260])
                return r.stdout

            expected = invoke()
            invoke("--out", "index")
            self.assertEqual((root / "index/lanes.csv").read_bytes(), expected)
            invoke("--verify", "index")
            invoke("--out", "index", status=2)
            (root / "carry.rpt").write_bytes(files["carry.rpt"] + b"\n")
            invoke("--verify", "index", status=2)


class Visibility(unittest.TestCase):
    def test_consistency(self):
        sha, roster, histogram = pins.roster()
        info = json.loads(pins.DEST.read_bytes())
        self.assertEqual(info["stimulus_csv_sha256"], sha)
        self.assertEqual(histogram, {0: 29, 1: 10, 2: 14, 3: 10, 4: 15})
        self.assertFalse(
            info["physical"] or info["approved"] or info["timing_simulation"]
        )
        self.assertEqual(info["measurements"], 0)
        self.assertEqual(
            [v.trial.id for v in roster if v.problems], info["negative_controls"]
        )
        self.assertEqual(
            [v.trial.id for v in roster if not v.problems], info["selected"]
        )
        for name, batch in pins.batches(roster).items():
            tiers = info["tiers"][name]
            self.assertEqual(
                tiers["mapped"]["response_sha256"], tiers["routed"]["response_sha256"]
            )
            self.assertEqual(
                tiers["rtl"]["response_sha256"],
                reader.sha(b"".join(b[3] for b in batch)),
            )
            self.assertEqual(len(batch), 312)
            for level in pins.PHASES:
                record = tiers[level]
                self.assertEqual(
                    reader.sha(b"".join(r[2] for r in batch)),
                    record["source_sha256"]["commands.txt"],
                )
                self.assertEqual(record["shots"], 312)
                if level != "rtl":
                    self.assertEqual(record["injections"], 624)
                    self.assertEqual(record["counts"]["arithmetic/visible"], 92)
                    self.assertEqual(record["counts"]["arithmetic/hidden"], 64)
                    self.assertEqual(record["counts"]["bypass_held/visible"], 64)

    def test_changed_readout(self):
        _, roster, _ = pins.roster()
        selected = next(r for r in roster if not r.problems)
        run = selected.trial.runs[0]
        lane = next(a for a in run.lanes if a.method != "control")
        broken = dataclasses.replace(lane, held=0xFE1234)
        with self.assertRaises(ValueError):
            pins.stimulus(
                selected.trial,
                dataclasses.replace(
                    run, lanes=tuple(broken if x == lane else x for x in run.lanes)
                ),
            )
        commands = next(iter(pins.batches([selected]).values()))
        normal = commands[0][3]
        with self.assertRaises(ValueError):
            pins.inspect(commands[:1], bytes([normal[0] ^ 1]) + normal[1:], False)
        with self.assertRaises(ValueError):
            pins.inspect(commands[:1], normal + normal[54:] * 4, True)
        with self.assertRaises(ValueError):
            pins.inspect(commands, normal, False)
