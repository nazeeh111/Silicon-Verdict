"""Protocol fixtures only. No connected-board access or physical observations."""

import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from bench import fixture
from bench.archive import collect
from bench.model import (LANES, check_bytes, check_plan, check_prediction, dumps, expected,
                         loads, schedule, sha)
from bench.reduce import Level, boundary, summarize, write_csv
from bench.trace import Pair, pair
from firmware import sv_board

BASE = Path("build/bench")


class Case(unittest.TestCase):
    def setUp(self):
        BASE.mkdir(exist_ok=True, parents=True)
        self.temp = tempfile.TemporaryDirectory(dir=BASE, ignore_cleanup_errors=True)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.run = self.root / "run"
        self.plan, self.setup, self.frozen = fixture.example(self.root)
        self.p = loads(self.plan.read_bytes())
        self.s = loads(self.setup.read_bytes())

    def save(self):
        self.plan.write_text(dumps(self.p))
        self.s["plan_sha256"] = sha(self.plan)
        self.setup.write_text(dumps(self.s))

    def acquire(self, rig=None):
        collect(self.run, self.plan, self.setup, self.frozen, rig or fixture.Fixture())

    def rows(self, energy=False):
        return summarize(self.run, self.frozen, energy=energy)


class Archive(Case):
    def test_complete_sweep(self):
        self.acquire()
        rows = self.rows()
        self.assertEqual([r["lane"] for r in rows], list(LANES))
        self.assertEqual([r["status"] for r in rows[:5]], [
            "bracketed", "bracketed", "left_censored", "right_censored", "nonmonotonic"])
        self.assertEqual((rows[0]["fail_lower_ps"], rows[0]["pass_upper_ps"]), (965, 1535))
        self.assertEqual((rows[0]["errors"], rows[0]["trials"]), (4, 16))
        self.assertTrue(all(r["evidence"] == "fixture" for r in rows))
        self.assertIsNone(rows[2]["fail_lower_ps"])
        self.assertIsNone(rows[3]["pass_upper_ps"])
        out = io.StringIO()
        write_csv(rows, out)
        self.assertEqual(len(out.getvalue().splitlines()), 13)
        power = self.rows(True)
        self.assertEqual(len(power), 8)
        self.assertTrue(all(r["delta_pj"] == 1040 and r["u_pj"] == 6 for r in power))
        self.assertTrue(all(abs(r["active_index"] - r["quiet_index"]) == 1 for r in power))
        with self.assertRaises(FileExistsError):
            self.acquire()

    def test_ambiguous_and_unqualified(self):
        a, b = Level(), Level()
        a.add(Pair(900, 1100, None), {2})
        b.add(Pair(1090, 1200, None), set())
        self.assertEqual(boundary([a, b], 2, 0), ("unresolved", None, None))
        self.assertEqual(boundary([a, b], 2, 1), ("invalid", None, None))

    def test_hidden_reversal(self):
        a, b, c = Level(), Level(), Level()
        for vector in (0, 1):
            a.add(Pair(900, 1000, None), {2} if vector == 0 else set(), vector)
            b.add(Pair(1100, 1200, None), {2} if vector == 1 else set(), vector)
            c.add(Pair(1400, 1500, None), set(), vector)
        self.assertEqual(boundary([a, b, c], 2, 0), ("nonmonotonic", None, None))

    def test_inconsistent_repeats(self):
        levels = []
        for q,n in zip((907,1025,1046,1154), (2,1,2,0)):
            level = Level()
            for i in range(2):
                level.add(Pair(q-1, q+1, None), {2} if i<n else set(), 0)
            levels.append(level)
        self.assertEqual(boundary(levels,2,0), ("nonmonotonic",None,None))
        self.assertEqual(boundary(levels,3,0)[0], "left_censored")

    def test_unobserved_energy(self):
        self.p["energy_lanes"] = []
        self.s["calibration"]["energy"] = None
        self.save()
        self.acquire()
        self.assertEqual(len(self.rows()), 12)
        with self.assertRaisesRegex(ValueError, "no energy"):
            self.rows(True)

    def test_energy_resolution(self):
        self.s["calibration"]["energy"]["u_pj"] = 520
        self.save()
        self.acquire()
        self.assertTrue(all(r["status"] == "below_resolution" for r in self.rows(True)))

    def test_invalidate_controls(self):
        class Fault(fixture.Fixture):
            def observe(self, event, *args):
                result = super().observe(event, *args)
                if event[0] == "timing" and event[3] == 1000:
                    result["dut"]["after"][15] += 1
                return result
        self.acquire(Fault())
        rows = self.rows()
        self.assertTrue(all(r["status"] == "invalid" and r["invalid_trials"] == 4
                            and r["pass_upper_ps"] is None for r in rows))
        self.assertTrue(all(r["delta_pj"] is None for r in self.rows(True)))

    def test_bad_environment_leaves_unsealed_run(self):
        class Drift(fixture.Fixture):
            def observe(self, event, *args):
                result = super().observe(event, *args)
                if event[0] == "timing":
                    result["temperature_c"] = 27
                return result
        with self.assertRaisesRegex(ValueError, "temperature"):
            self.acquire(Drift())
        self.assertNotIn('"sealed"', (self.run / "raw.jsonl").read_text())
        with self.assertRaisesRegex(ValueError, "temperature"):
            self.rows()

    def test_binding_and_tampering(self):
        self.acquire()
        frozen = self.frozen.read_bytes()
        self.frozen.write_bytes(frozen + b" ")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.rows()
        self.frozen.write_bytes(frozen)
        trace = self.run / "traces/00000001.csv"
        data = trace.read_bytes()
        trace.write_bytes(data + b"\n")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            self.rows()
        trace.write_bytes(data)
        file = self.run / "raw.jsonl"
        lines = file.read_bytes().splitlines(keepends=True)
        for corrupted in (lines[:-1], lines[:3] + lines[2:], lines + lines[-1:]):
            file.write_bytes(b"".join(corrupted))
            with self.assertRaises(ValueError):
                self.rows()

    def test_pure_plan_and_tier(self):
        check_plan(self.p)
        self.assertEqual(len(list(schedule(self.p))), 36)
        original = list(schedule(self.p))
        self.p["seed"] += 1
        self.assertNotEqual(original, list(schedule(self.p)))
        for change in (dict(vectors=[[1, 2, 1, 2]]), dict(repeats=True), dict(sweep_ps=[3, 3]),
                       dict(energy_lanes=[15]), dict(vectors=[[256, 0, 1, 1]])):
            with self.assertRaises(ValueError):
                check_plan(dict(self.p, **change))
        for value in ('{"x":1,"x":2}', '{"x":NaN}', '{"x":1e999}'):
            with self.assertRaises(ValueError):
                loads(value)
        with self.assertRaisesRegex(ValueError, "incompatible prediction"):
            check_prediction(loads(self.frozen.read_bytes()), "asic_silicon")
        self.s["calibration"]["valid_until"] = "2001-01-01T00:00:00Z"
        self.save()
        with self.assertRaisesRegex(ValueError, "calibration invalid"):
            self.acquire()
        self.assertFalse(self.run.exists())

    def test_clock_trace_checks(self):
        path = self.root / "scope.csv"
        fixture.waveform(path, 2000, "reference")
        c = self.s["calibration"]
        self.assertEqual(pair(path, c), Pair(1965, 2035, None))
        with self.assertRaisesRegex(ValueError, "reference"):
            pair(path, dict(c, reference_ps=2200))
        with self.assertRaisesRegex(ValueError, "period outside"):
            pair(path, c, 2200)
        with self.assertRaisesRegex(ValueError, "runt"):
            pair(path, dict(c, min_high_ps=375), 2000)
        text = path.read_text()
        for mutation in (text.replace("1000,0\n", "1000,900\n"),
                         text.replace("1000,0\n", "1000,nan\n"),
                         text.replace("1000,0\n", "1000,-100\n"),
                         text.replace("1000,0\n", "1000,501\n"),
                         text.replace("1000,0\n", ""),
                         text.replace("clk_mv", "voltage")):
            path.write_text(mutation)
            with self.assertRaises(ValueError):
                pair(path, c, 2000)


class SimBoard:
    """Minimal TT SDK test double. Only the serial transport relies on it."""
    def __init__(self):
        self.shuttle = SimpleNamespace(enabled=SimpleNamespace(name=sv_board.PROJECT))
        self.mode_str = "ASIC_RP_CONTROL"
        self.manual_project_clock = SimpleNamespace(monitoring=True)
        self.pins = SimpleNamespace(project_clk_driven_by_RP2=self.drive)
        self.ui_in = SimpleNamespace(value=0)
        self.uio_in = SimpleNamespace(value=0)
        self.uio_oe_pico = SimpleNamespace(value=0)
        self.uo_out = self
        self.is_auto_clocking = False
        self.driven = False
        self.reset = True
        self.manual = 0
        self.edges = 0

    def clk(self, value=None):
        return 0

    def drive(self, active):
        self.driven = active

    def clock_project_once(self, delay):
        if not self.driven:
            raise ValueError("no RP clock in external mode")
        self.manual += 1
        self.rise()

    def clock_project_stop(self):
        self.driven = False

    def reset_project(self, asserted):
        self.reset = asserted

    def rise(self):
        if self.reset:
            self.edges = 0
            self.vec = [0] * 4
            self.bank = [0] * 15
            return
        self.edges += 1
        self.sampled = self.bank + [self.edges]
        cmd, lane = divmod(self.uio_in.value, 32)
        if 1 <= cmd <= 4:
            self.vec[cmd - 1] = self.ui_in.value
        elif cmd in (5, 6):
            a, b = self.vec[:2] if cmd == 5 else self.vec[2:]
            self.bank = expected(a, b, self.edges, -1 if lane & 16 else lane)[:15]

    @property
    def value(self):
        cmd, idx = divmod(self.uio_in.value, 32)
        return (self.vec + [0x53, 0x56] if cmd == 7 else self.sampled)[idx]


class Firmware(Case):
    def test_smoke_and_mismatch(self):
        tt = SimBoard()
        with patch.object(sv_board, "sleep_ms", lambda _: None), patch("sys.stdout", io.StringIO()):
            out = sv_board.smoke(tt)
        self.assertEqual(out.pop("evidence"), "smoke_only")
        self.assertEqual(tt.manual, 9)
        self.assertEqual(tt.uio_oe_pico.value, 0)
        self.assertFalse(tt.driven)
        self.assertEqual(check_bytes(out, [0, 0, 255, 2], -1), (set(), []))
        out["after"][3] ^= 1
        errors, flags = check_bytes(out, [0, 0, 255, 2], -1)
        self.assertEqual(errors, {3})
        self.assertEqual(flags, ["unstable"])

    def test_wrong_project_or_ack(self):
        tt = SimBoard()
        tt.shuttle.enabled.name = "wrong"
        with self.assertRaisesRegex(ValueError, "shuttle"):
            sv_board.smoke(tt)
        self.assertEqual(tt.manual, 0)
        tt.shuttle.enabled.name = sv_board.PROJECT
        stream = iter(["SV1 tag trial 0 1 2 3 -1", "SV1 tag ack 1"])
        with self.assertRaisesRegex(ValueError, "sequence"):
            sv_board.serve(tt, lambda: next(stream), lambda s: None)
        self.assertFalse(tt.driven)
        self.assertEqual(tt.uio_oe_pico.value, 0)

    @unittest.skipUnless(hasattr(os, "openpty"), "POSIX pseudo-terminal")
    def test_transport_end_to_end(self):
        """USB CDC over a fresh pseudo-TTY and separate instrument subprocess."""
        import select
        import threading
        from bench.rig import Rig

        class SimulatedRig(Rig):
            evidence = "fixture"

        bridge = self.root / "adapter.py"
        bridge.write_text("""
from pathlib import Path
import sys, json
sys.path.insert(0, str(Path.cwd()))
from bench.fixture import waveform
for line in sys.stdin:
    msg = json.loads(line)
    op = msg["op"]
    answer = dict(id=msg["id"], state="isolated")
    if op in ("reference", "pair"):
        waveform(Path(msg["path"]), msg["period_ps"], msg.get("kind", "reference"))
    if op == "pair":
        answer.update(state="low", edges=2, voltage_mv=1000, temperature_c=25)
    if op == "single":
        answer.update(state="low", edges=1)
    print(json.dumps(answer), flush=True)
    if op == "isolate":
        break
""")
        self.s.update(bridge_sha256=sha(bridge), procedure_sha256=sha(self.frozen),
                      firmware_sha256=sha(Path("firmware/sv_board.py")))
        self.p.update(repeats=1, vectors=[[0, 0, 255, 2]], sweep_ps=[1000, 2000], energy_lanes=[2])
        self.save()
        master, slave = os.openpty()
        self.addCleanup(os.close, slave)
        self.addCleanup(os.close, master)
        tt = SimBoard()
        exceptions = []

        def send(line):
            if not line.startswith("SV1 WAIT"):
                os.write(master, (line + "\r\n").encode())

        def receive():
            buf = bytearray()
            while not buf.endswith(b"\r"):
                if not select.select([master], [], [], 15)[0]:
                    raise TimeoutError("virtual firmware timed out")
                buf.extend(os.read(master, 1))
            cmd = buf.decode().strip()
            if " ack " in cmd:
                tt.rise()
                if cmd.endswith(" 7"):
                    tt.rise()
            return cmd

        def server():
            try:
                sv_board.serve(tt, receive, send)
            except BaseException as exc:
                exceptions.append(exc)

        rig = SimulatedRig(os.ttyname(slave), bridge, self.frozen, self.setup, self.s, 10)
        with patch.object(sv_board, "sleep_ms", lambda _: None):
            thread = threading.Thread(target=server, daemon=True)
            thread.start()
            self.acquire(rig)
            thread.join(timeout=2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(exceptions, [])
        self.assertEqual(tt.manual, 0)
        self.assertFalse(tt.driven)
        self.assertEqual(tt.uio_oe_pico.value, 0)
        self.assertTrue(all(r["status"] == "left_censored" for r in self.rows()))
        self.assertEqual(self.rows(True)[0]["status"], "resolved")

    def test_manual_adapter_transcript(self):
        from bench.manual_adapter import run
        trace = self.root / "trace.csv"
        fixture.waveform(trace, 2000, "timing")
        commands = [
            dict(id="a", op="begin", setup_sha256=sha(self.setup), procedure_sha256=sha(self.plan)),
            dict(id="b", op="reference", period_ps=2000, path=str(trace)),
            dict(id="c", op="single", step=4),
            dict(id="d", op="pair", period_ps=2000, path=str(trace), kind="timing", lane=-1),
            dict(id="e", op="isolate"),
        ]
        stream = io.StringIO("\n".join(map(dumps, commands)))
        output = io.StringIO()
        answers = io.StringIO("OK\nOK\nOK\nOK\n1000\n25\nOK\n")
        with patch("sys.stdin", stream), patch("sys.stdout", output):
            run(answers, io.StringIO())
        replies = [loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual([r["id"] for r in replies], list("abcde"))
        self.assertEqual(replies[3]["edges"], 2)
        self.assertEqual(replies[3]["voltage_mv"], 1000)
        self.assertEqual(replies[4]["state"], "isolated")
