"""Mutation tests for published serial observations and the two acquisitions."""

import json
import unittest

from ..check import formatted, sha
from . import wire_record as v
from . import wire_restore as source


class Published(unittest.TestCase):
    def test_private_and_wrong_streams_blocked(self):
        for mode in v.MODES:
            blob = (v.STORE / (mode + ".z")).read_bytes()
            raw, doc = v.d.unpack(mode, blob)
            report = (v.STORE / (mode + ".json")).read_bytes()
            self.assertEqual(sha(blob), source.ARCHIVES[mode][3])
            self.assertEqual(sha(raw), source.ARCHIVES[mode][4])
            self.assertEqual(sha(report), v.SCORES[mode])
            self.assertEqual(sha(report), doc["report"])
            self.assertEqual(len(doc["tails"]), v.wire_check.SIZES[mode][0])
            self.assertEqual(doc["trial"]["wire"], sha(raw))
            self.assertFalse(doc["trial"]["approved"])
            self.assertFalse(doc["trial"]["physical"])
            self.assertEqual(doc["trial"]["decision"], "HOLD")
            self.assertEqual(formatted(json.loads(report)), report)
            for candidate in [
                blob[:-1],
                blob + b"extra",
                bytes([blob[0] ^ 1]) + blob[1:],
            ]:
                with self.assertRaises(ValueError):
                    v.reopen(mode, candidate)
            old = doc["trial"]
            altered = {**old, "approved": True, "physical": True}
            with self.assertRaises(ValueError):
                v.reopen(
                    mode, v.d.encode(raw, altered, doc["tails"], json.loads(report))
                )

    def test_transported_chunks(self):
        for m in v.MODES:
            blob = (v.STORE / (m + ".z")).read_bytes()

            def pack(x, mode=m):
                return [
                    {"title": v.d.TITLE, "annotation_level": "notice", "message": item}
                    for item in v.d.chunks(mode, x)
                ]

            rows = pack(blob)
            self.assertEqual(v.notice(m, rows[::-1]), blob)
            self.assertEqual(len(rows), 7 if m == "four" else 9)
            for invalid in (
                rows[1:],
                rows + rows,
                pack(blob + b"extra"),
                [{**rows[0], "title": "other"}, *rows[1:]],
                [{**rows[0], "annotation_level": "failure"}, *rows[1:]],
            ):
                with self.assertRaises(ValueError):
                    v.notice(m, invalid)

    def test_repeated_data_and_distinct_trials(self):
        for m in v.MODES:
            old = (v.STORE / (m + ".z")).read_bytes()
            blob = (v.REPEATED / (m + ".z")).read_bytes()
            raw, doc = v.d.unpack(m, blob)
            a, before = v.d.unpack(m, old)
            self.assertNotEqual(old, blob)
            self.assertEqual(sha(blob), v.COPIES[m])
            self.assertEqual(a, raw)
            self.assertEqual(doc["report"], before["report"])
            self.assertEqual(doc["report"], v.SCORES[m])
            self.assertNotEqual(doc["tails"], before["tails"])
            rows = [
                {"title": v.d.TITLE, "annotation_level": "notice", "message": part}
                for part in v.d.chunks(m, blob)
            ]
            self.assertEqual(v.notice(m, rows[::-1], repeat=True), blob)
            with self.assertRaises(ValueError):
                v.notice(m, rows)
            with self.assertRaises(ValueError):
                v.notice(m, rows[:-1], repeat=True)
            for invalid in (old, blob[:-1], blob + b"extra", blob[::-1]):
                with self.assertRaisesRegex(ValueError, "wrong repeat"):
                    v.repetition(m, invalid, None)

    def test_original_and_recovery_jobs(self):
        for m in v.MODES:
            for run, job, title, revision in (
                (source.RUN, source.JOBS[m], f"pairedwire ({m})", source.SOURCE),
                (v.AGAIN, v.FRESH[m], f"pairedwire ({m})", v.SECOND),
                (
                    v.REPLAY,
                    v.JOBS[m],
                    f"serialrecord ({m}, {source.ARCHIVES[m][0]})",
                    v.REV,
                ),
            ):
                data = {
                    "id": job,
                    "head_sha": revision,
                    "run_id": run,
                    "conclusion": "success",
                    "name": title,
                    "html_url": f"https://github.com/nazeeh111/Silicon-Verdict/actions/runs/{run}/job/{job}",
                    "steps": [
                        {"name": x, "conclusion": "success"} for x in v.STEPS[run]
                    ],
                }
                v.verify_job(m, run, data)
                for key, change in (
                    ("run_id", job),
                    ("head_sha", "0" * 40),
                    ("name", "pairedwire"),
                    ("conclusion", "skipped"),
                    ("steps", data["steps"][1:]),
                    ("steps", data["steps"][::-1]),
                    ("steps", data["steps"] + data["steps"]),
                ):
                    with self.assertRaises(ValueError):
                        v.verify_job(m, run, {**data, key: change})

    def test_partial_logs_do_not_satisfy_full_run(self):
        for m in v.MODES:
            raw, meta = v.d.unpack(m, (v.STORE / (m + ".z")).read_bytes())
            for missing in (raw[:-37], raw[296:], raw + raw[:37]):
                with self.assertRaises(ValueError):
                    v.wire_check.score(m, missing)
            self.assertEqual(
                [r["batch"] for r in meta["trial"]["results"]], list(v.wire.groups(m))
            )
            if m == "four":
                trace = (v.HERE / "wire-first.txt").read_bytes()
                self.assertEqual(v.wire.read(trace, v.wire.groups(m)[1]), raw[:296])
