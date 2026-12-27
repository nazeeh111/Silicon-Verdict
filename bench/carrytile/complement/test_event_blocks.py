"""Exercise real schedules, independent source reassembly and damaged checkpoints."""

import contextlib
import io
import json
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from . import check_event as check
from . import event_blocks as sim
from . import event_simultaneous as ev


class BlockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        links, layouts, schedule = ev.scalar.load()
        key = "transfer/carrybase"
        cls.entry = check.source(json.loads(check.EVENTS.read_bytes()))[key]
        cls.original = ev.experiment(
            links["transfer", "carrybase"], layouts[key]["injections"], 5
        )
        cls.full = check.procedures(schedule)
        cls.rows = links["transfer", "carrybase"]

    def test_ranges_and_views(self):
        # Exercise a cut inside a pair, several cuts per schedule and a short last block.
        plan = self.original
        for n in (1, 13, 57, 127, 128, 129):
            emitted = list(sim.split(plan, n))
            self.assertEqual([j for j, _ in emitted], list(range(0, 128, n)))
            self.assertEqual(b"".join(v[1] for _, v in emitted), plan[1])
            self.assertEqual(b"".join(v[2] for _, v in emitted), plan[2])
            self.assertEqual(sum(v[4] for _, v in emitted), plan[4])
            self.assertEqual([j for _, v in emitted for j in v[3]], plan[3])
            rebuilt = []
            for offset, v in emitted:
                lines = iter(v[0].splitlines())
                pairs = views = 0
                for i in range(len(v[3])):
                    line = next(lines)
                    seq, _, n = line.split()
                    self.assertEqual(int(seq), i)
                    rebuilt.append(
                        str(i + offset).encode() + b" " + line.partition(b" ")[2]
                    )
                    for _ in range(int(n)):
                        target = next(lines)
                        rebuilt.append(target)
                        views += int(target.split()[-1])
                        pairs += 1
                self.assertEqual(list(lines), [])
                self.assertEqual(views, v[4])
                self.assertEqual(108 * pairs, len(v[2]))
            self.assertEqual(b"\n".join(rebuilt) + b"\n", plan[0])

    def test_incomplete(self):
        p, n, f, ids, v = self.original
        for wrong in (
            (p, n[1:], f, ids, v),
            (p, n, f[:-1], ids, v),
            (p, n, f, ids, v + 1),
            (p + b"9 2 1\n", n, f, ids, v),
            (b"7" + p[1:], n, f, ids, v),
            (p[:200], n, f, ids, v),
        ):
            with self.assertRaises(ValueError):
                list(sim.split(wrong, 31))

    def test_full_transfer(self):
        program, faults, views = check.reconstruct(self.full, self.rows)
        self.assertEqual(sim.digest(program), self.entry["stimuli"])
        full = (
            program,
            b"".join(self.full[1]),
            faults,
            list(range(check.CASES)),
            views,
        )
        blocks = list(sim.split(full, 512))
        self.assertEqual(len(blocks), 27)
        part = blocks[-1][1]
        spec = sim.identity(self.entry, "test", blocks[-1][0], part)
        self.assertEqual(spec["commands"], 336)
        self.assertIn("-DCOUNT=336", spec["compile"])
        self.assertEqual(sum(len(v[2]) for _, v in blocks), self.entry["fault_bytes"])
        self.assertEqual(sum(v[4] for _, v in blocks), self.entry["views"])
        self.assertFalse(spec["physical"])
        with self.assertRaisesRegex(ValueError, "nonconsecutive"):
            sim.identity(self.entry, "test", 0, part)

    def test_sealing(self):
        meta = {"first": 3, "version": "test A"}
        streams = (b"scan", b"forced", b"probes")
        buf = sim.formatted(meta) + b"".join(streams)
        packed = zlib.compress(buf)
        self.assertEqual(sim.unpack(packed, meta, streams), list(streams))
        for damaged in (
            packed[:-1],
            packed + b"x",
            packed + packed,
            zlib.compress(buf + b"x"),
        ):
            with self.assertRaisesRegex(ValueError, "block size"):
                sim.unpack(damaged, meta, streams)
        with self.assertRaisesRegex(ValueError, "different simulator"):
            sim.unpack(packed, dict(meta, first=4), streams)
        for i, name in enumerate(sim.STREAMS):
            modified = list(streams)
            modified[i] = b"Z" + modified[i][1:]
            with self.assertRaisesRegex(ValueError, "block mismatch " + name):
                sim.unpack(packed, meta, modified)

    def test_resume(self):
        # A fixture engine exercises publication only, with no claims about simulation.
        program, faults, views = check.reconstruct(self.full, self.rows)
        part = next(
            sim.split(
                (
                    program,
                    b"".join(self.full[1]),
                    faults,
                    list(range(check.CASES)),
                    views,
                ),
                19,
            )
        )[1]
        pins = b"1\n" * 19
        output = (part[1], part[2], pins)
        record = {
            **self.entry,
            "commands": 19,
            "compile": ["iverilog", "-DCOUNT=19"],
            "stimuli": sim.digest(part[0]),
            "views": part[4],
            "returned": {
                k: sim.digest(v) for k, v in zip(sim.STREAMS, output, strict=True)
            },
        }

        def once(_path, _net, _names, job):
            return dict(
                zip(sim.STREAMS, (job[1], job[2], b"1\n" * len(job[3])), strict=True)
            ), sim.identity(record, "example", job[3][0], job)

        with (
            tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder,
            patch.object(ev, "evaluate", side_effect=once) as engine,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            root = Path(folder).resolve()
            opts = (root, record, "example", part, pins, b"test", ["A"], 8)
            self.assertFalse(sim.replay(*opts, limit=1))
            self.assertFalse((root / "record.json").exists())
            self.assertEqual(engine.call_count, 1)
            self.assertTrue(sim.replay(*opts))
            self.assertTrue(sim.replay(*opts))
            self.assertEqual(engine.call_count, 3)
            summary = json.loads((root / "record.json").read_bytes())
            self.assertEqual([v["stop"] for v in summary["blocks"]], [8, 16, 19])
            self.assertEqual(summary["decision"], "HOLD")
            self.assertNotIn("compile", summary)
            with self.assertRaisesRegex(ValueError, "conflicting result"):
                sim.publish(root / "record.json", b"wrong")
            damaged = root / "blocks-8/00008.z"
            damaged.write_bytes(damaged.read_bytes() + b"extra")
            with self.assertRaisesRegex(ValueError, "block size"):
                sim.replay(*opts)
            self.assertEqual(engine.call_count, 3)
