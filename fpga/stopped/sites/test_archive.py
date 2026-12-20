"""Tamper and directional tests against the four Linux transcripts."""

import base64
import unittest
import zlib

from . import archive, check, control
from . import network as n
from . import transition as t
from .check import MODES


def example(tag):
    run, job, revision = archive.JOBS[tag]
    data = {
        "jobs": [
            {
                "run_id": run,
                "id": job,
                "name": "sites",
                "status": "completed",
                "conclusion": "success",
                "head_sha": revision,
            }
        ]
    }
    notes = []
    for mode in MODES:
        path = archive.STORE / mode
        if tag == "control":
            path /= "control"
        notes.append(
            {
                "title": "Stopped register probe",
                "message": (path / "run.json").read_text(),
                "annotation_level": "notice",
            }
        )
        text = base64.b64encode(
            zlib.compress((path / "observe.log").read_bytes(), 9)
        ).decode()
        notes.append(
            {
                "title": "Pin and storage readings " + mode,
                "message": text,
                "annotation_level": "notice",
            }
        )
    return data, notes


class Recorded(unittest.TestCase):
    def test_job_recovery(self):
        online = {}
        for tag in archive.JOBS:
            jobs, notes = example(tag)
            online[tag] = archive.recover(tag, jobs, notes[::-1])
            for key, val in (
                ("head_sha", "bad"),
                ("name", "uart"),
                ("id", 1),
                ("conclusion", "skipped"),
                ("status", "queued"),
            ):
                bad = {"jobs": [{**jobs["jobs"][0], key: val}]}
                with self.assertRaises(ValueError):
                    archive.recover(tag, bad, notes)
            for wrong in (
                notes[:2],
                notes * 2,
                [{**notes[0], "annotation_level": "warning"}, *notes[1:]],
            ):
                with self.assertRaises(ValueError):
                    archive.recover(tag, jobs, wrong)
            z = base64.b64decode(notes[1]["message"])
            for corrupt in (
                z[:-1],
                z + z,
                z + b"x",
                z[1:],
                zlib.compress(b"A" * 10000),
            ):
                with self.assertRaises(ValueError):
                    archive.unroll(tag, "four", base64.b64encode(corrupt).decode())
            with self.assertRaises(ValueError):
                archive.unroll(tag, "exchange4", notes[1]["message"])
        for mode in MODES:
            archive.read(mode, online=online)

    def test_mutated_trace(self):
        raw = archive.read("four")
        for key in raw:
            body = bytearray(raw[key])
            body[len(body) // 2] ^= 1
            with self.assertRaises((ValueError, KeyError)):
                control.inspect("four", {**raw, key: bytes(body)})
        with self.assertRaises(ValueError):
            control.inspect("exchange4", raw)

    def test_real_wires_and_coordinates(self):
        for m in MODES:
            probe = archive.read(m)
            rows, mapping, reduced, _, _ = control.inspect(m, probe)
            self.assertEqual(len(check.sites(probe["post.v"])), 144)
            self.assertEqual(len(mapping), 64)
            self.assertEqual(len(rows), 22)
            self.assertEqual(
                (archive.STORE / m / "observe.log").read_bytes(), reduced["observe.log"]
            )
            locations = {(r["x"], r["y"], r["slot"]) for r in mapping + rows}
            self.assertEqual(len(locations), 86)


class Cones(unittest.TestCase):
    def test_scalar_operators(self):
        for text, target in (
            ("1'b0", 0),
            ("!1'b0", t.FULL),
            ("1 | 0 & 0", t.FULL),
            ("n1 ? (n2 ? 1 : 0) : !n2", t.FULL ^ t.A[0] ^ t.Q[1]),
            ("(n1 & n2) | ((n1 | n2) & 1'b1)", t.A[0] | t.Q[1]),
        ):
            tree, _ = n.parse(text)
            inputs = {
                "n1": t.A[0],
                "n2": t.Q[1],
                "1": t.FULL,
                "1'b1": t.FULL,
                "0": 0,
                "1'b0": 0,
            }
            self.assertEqual(t.expr(tree, inputs.__getitem__), target)
        for bad in ("", "n1 |", "n1 ? n2", "0 0", "(1", "0#", "0 + 1", "x", "n1^n2"):
            with self.assertRaises(ValueError):
                n.parse(bad)

    def test_mask_planes(self):
        for i in (0, 1, 2, 3, 255, 256, 257, 511, 17271, 32768, 65534, 65535):
            self.assertEqual(t.at(t.A, i), i % 256)
            self.assertEqual(t.at(t.Q, i), i // 256)
        self.assertEqual(len(set(t.COMMANDS)), 34)

    def test_wrong_enable_or_command(self):
        trial = t.Trial("four", archive.read("four"))
        key = trial.regs[0]
        r = trial.net.regs[key]
        with self.assertRaises(ValueError):
            trial.evaluate(49)
        with self.assertRaises(ValueError):
            trial.evaluate(0, "invalid_gate")
        trial.net.regs[key] = r._replace(enable="1'b0")
        with self.assertRaisesRegex(ValueError, "command 0 address 6"):
            trial.verify()
        trial.net.regs[key] = r
        first = next(k for k, v in trial.inputs.items() if v == "cmd0")
        second = next(k for k, v in trial.inputs.items() if v == "cmd1")
        trial.inputs[first], trial.inputs[second] = (
            trial.inputs[second],
            trial.inputs[first],
        )
        self.assertNotEqual(trial.evaluate(22)[:8], t.A)


if __name__ == "__main__":
    unittest.main()
