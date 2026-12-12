"""Synthetic phase fixtures only. No instrument, firmware or device access."""

import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from bench import phase
from bench.model import check_bytes, check_prediction, digest, dumps, expected, sha


def profile():
    def channel(plane, delay):
        return dict(plane=plane, threshold_mv=500, delay_ps=delay, u_ps=1, u_mv=5)

    scope = dict(id="fixture", valid_from="2025-01-01T00:00:00Z", valid_until="2026-01-01T00:00:00Z",
                 select=channel("fixture_ui0", 20), clock=channel("fixture_clk", 30),
                 min_mv=-50, max_mv=1000, low_max_mv=100, high_min_mv=800, max_sample_ps=10,
                 min_guard_ps=50, min_high_ps=40, deskew_u_ps=1, jitter_ps=2, spread_ps=5,
                 max_error_ps=40, reference_ps=50, reference_u_ps=3, drift_ps=5)
    return dict(schema="sv-phase-freeze-v1", endpoint=phase.ENDPOINT, evidence="phase_fixture",
                run_id="fixture", gds_sha256=digest(b"fixture"), procedure_sha256=digest(b"fixture"),
                condition_id="fixture", voltage_mv=1000, temperature_c=20, tolerance_mv=10,
                tolerance_c=2, u_mv=1, u_c=0.5, vectors=phase.REQUIRED, early_ps=-200, late_ps=240,
                grid_ps=[-80, 20, 100], repeats=2, seed=20, scope=scope,
                lanes={str(i): "fixture" for i in phase.LANES},
                predicted_phase_ps={str(i): 25 for i in phase.LANES})


def samples(delay, width=70):
    return [[t, 900 * int(t >= 20), 900 * int(30 + delay <= t < 30 + delay + width)]
            for t in range(-400, 601, 10)]


def record(f, event):
    kind, i, _, delay = event
    row = dict(utc="2025-07-01T00:00:00Z", event=event, samples=samples(delay))
    if i >= 0:
        vector = f["vectors"][i]
        a, b, c, d = vector
        after = expected(a, b, 7) if delay <= 20 else expected(c, d, 7)
        row.update(voltage_mv=1000, temperature_c=20,
                   dut=dict(vector=vector, diag=vector + [0x53, 0x56], before=expected(a, b, 6),
                            after=after, again=after.copy()))
    return row


class Phase(unittest.TestCase):
    def setUp(self):
        directory = Path("work/bench")
        directory.mkdir(parents=True, exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=directory, ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.freeze, self.raw = self.root / "freeze.json", self.root / "observations.jsonl"
        self.f = profile()

    def archive(self, mutate=lambda rows: None):
        self.freeze.write_text(dumps(self.f) + "\n")
        head = dict(schema="sv-phase-raw-v1", endpoint=phase.ENDPOINT, evidence="phase_fixture",
                    freeze_sha256=sha(self.freeze), gds_sha256=self.f["gds_sha256"],
                    lab_id="fixture", lot_id="fixture", device_id="fixture")
        rows = [record(self.f, event) for event in phase.schedule(self.f)]
        mutate(rows)
        payload = "".join(dumps(x) + "\n" for x in [head, *rows]).encode()
        seal = dict(phase_sha256=hashlib.sha256(payload).hexdigest(), observations=len(rows))
        self.raw.write_bytes(payload + (dumps(seal) + "\n").encode())

    def test_complete_and_deskew(self):
        self.archive()
        report = phase.validate(self.freeze, self.raw)
        self.assertEqual(report["evidence"], "phase_fixture")
        self.assertEqual(report["raw_sha256"], sha(self.raw))
        self.assertEqual(len(report["results"]), 90)
        row = report["results"][2]
        self.assertEqual((row["lane"], row["status"], row["mismatches"]), (2, "bracketed", [2, 2, 0]))
        self.assertEqual([row["failed_phase_lower_ps"], row["passed_phase_upper_ps"]], [5, 115])
        self.assertEqual(report["results"][30]["status"], "insensitive")  # B-only, echo A
        self.assertEqual(phase.phase(samples(-80), self.f["scope"]), (-95, -65))

    def test_missing_double_or_distorted_edges(self):
        for column in (1, 2):
            for pulse in ("missing", "extra", "runt", "overvoltage"):
                trace = samples(20)
                for row in trace:
                    if pulse == "missing":
                        row[column] = 0
                    elif pulse == "extra" and -200 <= row[0] < -120:
                        row[column] = 900
                    elif pulse == "runt" and row[0] == -180:
                        row[column] = 500
                    elif pulse == "overvoltage" and row[0] == 90:
                        row[column] = 1200
                with self.subTest(column=column, pulse=pulse), self.assertRaises(ValueError):
                    phase.phase(trace, self.f["scope"])
        with self.assertRaisesRegex(ValueError, "runt"):
            phase.phase(samples(20, 30), self.f["scope"])
        with self.assertRaisesRegex(ValueError, "simultaneous"):
            phase.phase(samples(20)[::2], self.f["scope"])

    def test_clock_controls_and_diagnostics(self):
        for index in (1, 2):  # deliberately early and late
            for field, lane in (("diag", 4), ("after", 15), ("after", 2), ("before", 3), ("again", 1)):
                row = record(self.f, list(phase.schedule(self.f))[index])
                dut = row["dut"]
                dut[field][lane] ^= 1
                if field == "after":
                    dut["again"] = dut["after"].copy()
                with self.assertRaises(ValueError):
                    phase.readback(dut, self.f["vectors"][0], row["event"][0])

    def test_drift_jitter_and_tampering(self):
        for shift, text in ((10, "drift"), (20, "known delay")):
            self.archive(lambda rows: rows[-1].update(samples=samples(50 + shift)))
            with self.assertRaisesRegex(ValueError, text):
                phase.validate(self.freeze, self.raw)

        def jitter(rows):
            target = next(r for r in rows if r["event"][0] == "sample")
            target["samples"] = samples(target["event"][3] + 10)
        self.archive(jitter)
        with self.assertRaisesRegex(ValueError, "jitter"):
            phase.validate(self.freeze, self.raw)
        self.archive()
        original = self.raw.read_bytes()
        self.raw.write_bytes(original + b"\n")
        with self.assertRaisesRegex(ValueError, "seal"):
            phase.validate(self.freeze, self.raw)
        self.raw.write_bytes(original)
        self.freeze.write_bytes(self.freeze.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "binding"):
            phase.validate(self.freeze, self.raw)

    def test_order_and_environment(self):
        self.archive(lambda rows: rows[5].update(voltage_mv=1300))
        with self.assertRaisesRegex(ValueError, "environment"):
            phase.validate(self.freeze, self.raw)
        self.archive(lambda rows: rows.pop(9))
        with self.assertRaisesRegex(ValueError, "order"):
            phase.validate(self.freeze, self.raw)
        self.archive(lambda rows: rows[1].update(utc="2026-01-01T00:00:00Z"))
        with self.assertRaisesRegex(ValueError, "calibration interval"):
            phase.validate(self.freeze, self.raw)

    def test_masked_repeat_contradiction(self):
        for counts in ((2,1,2,0), (2,0,2,0)):
            groups = [[(q-1,q+1,{2} if i<n else set()) for i in range(2)]
                      for q,n in zip((907,1025,1046,1154), counts)]
            self.assertEqual(phase._bracket(groups,2), ["nonmonotonic", None, None])
            self.assertEqual(phase._bracket(groups,3)[0], "left_censored")
        # A contradiction within a single level is also evidence.
        self.assertTrue(phase.contradictory([[(2,3,{2}),(0,1,set())]],2))
        self.assertFalse(phase.contradictory([[(1,3,{2}),(0,1,set())]],2))

    def test_flags(self):
        fail = [(0, 10, {2})]
        ok = [(20, 30, set())]
        for points, status in (([fail, ok], "bracketed"), ([ok, [(40, 50, {2})]], "nonmonotonic"),
                              ([ok, ok], "unresolved"), ([fail], "right_censored"),
                              ([ok], "left_censored")):
            self.assertEqual(phase._bracket(points, 2)[0], status)

    def test_mode_separation(self):
        with self.assertRaises(ValueError):
            check_prediction(self.f, "fixture")
        with self.assertRaises(ValueError):
            phase.check(dict(self.f, schema="sv-physical-v1"))
        row = record(self.f, ["sample", 0, 0, 100])["dut"]
        wrong, flags = check_bytes(dict(row, lane=-1), row["vector"], -1)
        self.assertTrue(15 in wrong and "control" in flags)
        row["again"][15] = row["after"][15] = 8
        with self.assertRaisesRegex(ValueError, "count"):
            phase.readback(row, row["vector"], "sample")

    @unittest.skipUnless(shutil.which("iverilog") and shutil.which("vvp"), "Icarus required")
    def test_generated_phase_rtl(self):
        from asic.phase import variant
        source = variant(Path("src/project.v").read_text())
        (self.root / "variant.v").write_text(source)
        steps = []
        for a, b, c, d in phase.REQUIRED:
            for early in (True, False):
                steps.append("rst=0; tick; rst=1;")
                for cmd, data in enumerate((a, b, c, d), 1):
                    steps.append(f"ui={data}; ctl={32 * cmd + 16}; tick;")
                steps.append("ui=0; ctl=176; tick; tick;")
                for lane, value in enumerate(expected(a, b, 6)):
                    steps.append(f"verify({lane},{value});")
                steps.append("ctl=255; #20;")
                steps.append("tick; #20; ui=1;" if early else "ui=1; #20; tick;")
                result = expected(a, b, 7) if early else expected(c, d, 7)
                for lane, value in enumerate(result):
                    steps.append(f"verify({lane},{value});")
                for lane, value in enumerate((a, b, c, d, 83, 86)):
                    steps.append(f"verify({224+lane},{value});")
                for lane, value in enumerate(result):
                    steps.append(f"verify({lane},{value});")
        tb = """
module sim;
  reg [7:0] ui=0, ctl=0;
  wire [7:0] out, drive, oe;
  reg clk=0, rst=0;
  tt_um_silicon_verdict dut(ui,out,ctl,drive,oe,1'b1,clk,rst);
  task tick; begin #10; clk=1; #10; clk=0; end endtask
  task verify(input [7:0] k, input [7:0] y);
    begin ctl=k; #10; if (out !== y || oe !== 0) $fatal(1,"read %d",k); end
  endtask
  initial begin
""" + "\n".join(steps) + '\n$display("PASS"); $finish; end endmodule\n'
        (self.root / "tb.v").write_text(tb)
        subprocess.run(["iverilog", "-g2012", "-s", "sim", "-o", "test", "tb.v", "variant.v"],
                       cwd=self.root, check=True, timeout=30)
        result = subprocess.run(["vvp", "test"], cwd=self.root, check=True,
                                stdout=subprocess.PIPE, timeout=30)
        self.assertIn(b"PASS", result.stdout)
