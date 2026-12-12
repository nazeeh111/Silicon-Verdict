"""Synthetic directional instrument checks for the feedback vehicle only."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from firmware.accumulator import run
from . import accumulator as dut
from .grid_demo import settings, waveform
from .model import dumps, expected, loads, sha


def scope_settings():
    plan = settings("toy", [20, 60, 100, 140, 180])
    base = plan.pop("scope")
    plan["scope"] = {"rise": base, "fall": deepcopy(base)}
    plan["scope"]["fall"]["select"]["threshold_mv"] = 410
    return plan


def panel():
    return dict(
        arms={
            "rise": dict(
                lanes=[2, 7, 3, 6], shorter="direct", bit=3, vector=0, screen_pass=True
            ),
            "fall": dict(
                lanes=[8, 13, 10, 11],
                shorter="direct",
                bit=0,
                vector=1,
                screen_pass=False,
            ),
        },
        vectors=[[6, 1, 7, 1], [7, 1, 6, 1]],
        gds_sha256="a" * 64,
        commitment_sha256="b" * 64,
    )


def time_samples(delay, sign):
    return [[t, x if sign == "rise" else 900 - x, y] for t, x, y in waveform(delay)]


class Readout:
    def __init__(self):
        self.raw = []
        self.isolated = False
        self.n = 0

    def begin(self):
        return "ready_low"

    def slow(self, rel, cmd, v):
        self.raw.append((rel, cmd, v))
        if cmd == 31:
            self.b = v

    def read(self, n):
        self.n += 1
        return ([self.b] * 15 + [160])[n] if self.n <= 16 else self.result[n]

    def capture(self, cmd, a, c, d):
        if cmd != 47 or a ^ c != 1:
            raise ValueError("invalid operation")
        self.result = expected(c if d >= 0 else a, self.b, 161)
        return time_samples(d, dut.edge(a))

    def isolate(self):
        self.isolated = True
        return "isolated"


class Controller(unittest.TestCase):
    def test_read_and_release(self):
        for v in panel()["vectors"]:
            for d in (-50, 50):
                adapter = Readout()
                answer, trace = run(adapter, v, d)
                self.assertEqual(
                    adapter.raw, [(False, 0, 0), (True, 31, 1), (True, 48, v[0])]
                )
                self.assertTrue(adapter.isolated)
                self.assertEqual(adapter.n, 48)
                self.assertFalse(dut.readback(answer, v, "early" if d < 0 else "late"))
                self.assertEqual(
                    dut.crossing(
                        trace, scope_settings()["scope"][dut.edge(v[0])], dut.edge(v[0])
                    ),
                    (d - 7, d + 7),
                )

    def test_mismatched_direction_and_swing(self):
        s = scope_settings()["scope"]["fall"]
        raw = time_samples(10, "fall")
        with self.assertRaises(ValueError):
            dut.crossing(raw, s, "rise")
        for v in (-999, 5000):
            with self.assertRaises(ValueError):
                bad = deepcopy(raw)
                bad[3][1] = v
                dut.crossing(bad, s, "fall")
        raw[4][1] = 0
        with self.assertRaises(ValueError):
            dut.crossing(raw, s, "fall")

    def test_preload_interlock(self):
        a = Readout()
        a.read = lambda n: 0
        with self.assertRaisesRegex(RuntimeError, "preload"):
            run(a, [6, 1, 7, 1], 50)
        self.assertTrue(a.isolated)
        self.assertFalse(hasattr(a, "result"))
        with self.assertRaises(ValueError):
            run(a, [6, 1, 5, 1], 50)
        a.begin = lambda: "busy"
        a.isolated = False
        with self.assertRaises(RuntimeError):
            run(a, [6, 1, 7, 1], 50)
        self.assertTrue(a.isolated)

    def test_invalid_status(self):
        v = [6, 1, 7, 1]
        for bad in (160, 163, 167, 169):
            data, _ = run(Readout(), v, 50)
            data["after"][15] = data["again"][15] = bad
            with self.assertRaises(ValueError):
                dut.readback(data, v, "sample")


class Synthetic(unittest.TestCase):
    def setUp(self):
        stub = patch.object(dut, "specification", panel)
        stub.start()
        self.addCleanup(stub.stop)
        base = Path("build/feedback-tests")
        base.mkdir(exist_ok=True, parents=True)
        temp = TemporaryDirectory(dir=base, ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.plan = folder / "fixture.json"
        self.protocol = folder / "fixture.txt"
        self.raw = folder / "synthetic.jsonl"
        self.protocol.write_text("Synthetic crossing fixture for tests only.\n")
        f = dut.bind(scope_settings(), self.protocol.read_bytes(), fixture=True)
        self.plan.write_text(dumps(f) + "\n")
        self.stamp = sha(self.plan)
        self.rows = [dut.header(f, self.stamp)]
        for cmd in dut.compile_plan(self.plan):
            e = cmd["event"]
            kind, i, _, delay, sign = e
            r = dict(
                utc="2000-01-01T12:00:00Z", event=e, samples=time_samples(delay, sign)
            )
            if i != -1:
                v = f["vectors"][i]
                self.assertIn(["capture", 47, v[0], v[2], delay], cmd["operations"])
                self.assertEqual(cmd["operations"][-1], ["isolate"])
                data, _ = run(Readout(), v, delay)
                if kind == "sample":
                    for lane in [2, 7, 3, 6] if i == 0 else [8, 13, 10, 11]:
                        slow = lane in (3, 6, 8, 13)
                        if delay < (130 if slow else 50):
                            data["after"][lane] ^= 8 if i == 0 else 1
                            data["again"][lane] = data["after"][lane]
                r.update(dut=data, voltage_mv=1000, temperature_c=0)
            self.rows.append(r)
        self.first = next(
            i for i, r in enumerate(self.rows) if r.get("event", [""])[0] == "sample"
        )

    def replay(self, rows=None):
        self.raw.write_text("".join(dumps(v) + "\n" for v in rows or self.rows))
        return dut.replay(self.plan, self.raw, self.stamp, self.protocol)

    def test_strict_reversal(self):
        result = self.replay()
        self.assertEqual(result["evidence"], "accumulator_fixture")
        self.assertIs(result["operator_identity_verified"], False)
        self.assertEqual(result["events"], 32)
        a, b = (result["comparisons"][name] for name in ("rise", "fall"))
        self.assertEqual((a["status"], b["status"]), ("agrees", "reverses"))
        self.assertEqual(a["excess_lead_ps"], [[0, 0], [0, 0]])
        self.assertEqual(b["excess_lead_ps"], [[26, 134], [26, 134]])
        self.assertFalse(b["forecast_cleared_screen"])

    def test_reject_edit(self):
        for field in (
            "event",
            "scope",
            "preload",
            "unstable",
            "xor",
            "temperature",
            "reorder",
            "identity",
            "short",
        ):
            with self.subTest(field=field):
                rows = deepcopy(self.rows)
                r = rows[self.first]
                if field == "event":
                    r["event"][-1] = "other"
                elif field == "scope":
                    r["samples"][1][0] += 15
                elif field == "preload":
                    r["dut"]["before"][8] ^= 1
                elif field == "unstable":
                    r["dut"]["again"][10] ^= 2
                elif field == "xor":
                    r["dut"]["after"][14] ^= 1
                    r["dut"]["again"][14] ^= 1
                elif field == "temperature":
                    r["temperature_c"] = 2
                elif field == "reorder":
                    rows[4], rows[5] = rows[5], rows[4]
                elif field == "identity":
                    rows[0]["evidence"] = "declared_device_capture"
                elif field == "short":
                    rows.pop()
                with self.assertRaises(ValueError):
                    self.replay(rows)

    def test_changed_procedure_and_forecast(self):
        self.protocol.write_text("replaced")
        with self.assertRaises(ValueError):
            self.replay()
        f = loads(self.plan.read_bytes())
        f["arms"]["fall"]["bit"] = 2
        with self.assertRaises(ValueError):
            dut.check(f)
        self.plan.write_text(dumps(f))
        with self.assertRaises(ValueError):
            self.replay()


if __name__ == "__main__":
    unittest.main()
