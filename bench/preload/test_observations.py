"""Damage the actual simulation outputs and public job receipts in memory."""

import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from . import observations as o
from . import readback


class Archive(unittest.TestCase):
    def test_uniform_has_four_distinct_identities(self):
        saved = o.offline()
        self.assertEqual(sum(map(len, saved.values())), 26784960)
        self.assertEqual(len(set(saved.values())), 3)
        self.assertEqual(len({saved[k] for k in o.UNIFORM}), 1)
        self.assertEqual(
            len({readback.reference(k)["chip_sha256"] for k in o.UNIFORM}), 4
        )
        self.assertEqual(
            saved["mixed-rtl"][:32], (b"\0" * 12 + bytes.fromhex("09d000a0")) * 2
        )

    def test_corrupt_member(self):
        ref = readback.reference("most")
        buf = (o.ROOT / o.member("most")).read_bytes()
        data = o.decode(buf, ref)
        self.assertEqual(len(data), 4258080)
        for example in (
            buf[:-1],
            buf + buf,
            buf + b"\0",
            buf[:40] + bytes([buf[40] ^ 1]) + buf[41:],
            (o.ROOT / o.member("fewest")).read_bytes(),
        ):
            with self.assertRaises(ValueError):
                o.decode(example, ref)
        with self.assertRaises(ValueError):
            o.decode(buf, {**ref, "read_bytes": len(data) - 1})

    def test_fault_logs(self):
        ref = readback.reference("mixed-rtl")
        logs = json.loads((o.ROOT / "index.json").read_bytes())["cases"]["mixed-rtl"][
            "logs"
        ]
        o.diagnostics(ref, logs)
        for k in logs:
            for change in (
                "",
                logs[k] + "trailing text",
                logs[k][1:],
                logs[str((int(k) + 1) % 5)],
            ):
                with self.assertRaises(ValueError):
                    o.diagnostics(ref, {**logs, k: change})
        with self.assertRaises(ValueError):
            o.diagnostics(ref, {k: v for k, v in logs.items() if k != "1"})

    def test_manifest(self):
        initial = json.loads((o.ROOT / "index.json").read_bytes())
        with TemporaryDirectory() as d:
            path = Path(d)
            for name in {o.member(k) for k in o.CASES}:
                (path / name).write_bytes((o.ROOT / name).read_bytes())
            manifest = path / "index.json"
            for key, value in (
                ("approved", True),
                ("decision", "APPROVE"),
                ("devices", 1),
                ("physical", 0),
                ("linux_revision", "0" * 40),
            ):
                manifest.write_bytes(o.v.package({**initial, key: value}))
                with self.assertRaises(ValueError):
                    o.offline(path)
            doc = copy.deepcopy(initial)
            doc["cases"]["mixed-rtl"] = doc["cases"]["swapped-rtl"]
            manifest.write_bytes(o.v.package(doc))
            with self.assertRaises(ValueError):
                o.offline(path)

    def test_changed_model_same_bytes(self):
        # Uniform responses are identical. A receipt swap still invalidates a comparison.
        with TemporaryDirectory() as d:
            p = Path(d)
            a, b = map(readback.reference, ("mixed-rtl", "mixed-gates"))
            self.assertEqual(a["readback"], b["readback"])
            (p / "run.json").write_bytes(o.v.package(a))
            with self.assertRaisesRegex(ValueError, "receipt"):
                o.sample("mixed-gates", b, b"", p)
            with self.assertRaisesRegex(ValueError, "receipt"):
                o.sample("mixed-gates", a, b"", p)


class Linux(unittest.TestCase):
    def test_crosscheck(self):
        jobs = {"jobs": []}
        annotations = {}
        for mode, num in o.JOBS.items():
            jobs["jobs"].append(
                {
                    "name": f"preload ({mode})",
                    "id": num,
                    "head_sha": o.LINUX,
                    "run_id": o.RUN,
                    "status": "completed",
                    "conclusion": "success",
                }
            )
            annotations[num] = []
            for name in o.CASES:
                ref = readback.reference(name)
                if ref["assignment"] == mode:
                    title = (
                        "Stopped mixed cycle"
                        if name in o.UNIFORM
                        else "Dispersed launch order"
                    )
                    annotations[num].append(
                        {
                            "title": title,
                            "message": json.dumps(ref),
                            "annotation_level": "notice",
                        }
                    )
        self.assertEqual(set(o.crosscheck(jobs, annotations.get)), set(o.CASES))
        for key, val in (
            ("conclusion", "failure"),
            ("run_id", 1),
            ("head_sha", "bad"),
            ("id", 0),
        ):
            changed = copy.deepcopy(jobs)
            changed["jobs"][0][key] = val
            with self.assertRaises(ValueError):
                o.crosscheck(changed, annotations.get)
        j = o.JOBS["mixed"]
        for mutation in ([], annotations[j] * 2, annotations[o.JOBS["swapped"]]):
            with self.assertRaises(ValueError):
                o.crosscheck(jobs, {**annotations, j: mutation}.get)
        for key, val in (
            ("message", "{}"),
            ("title", "Dispersed launch order"),
            ("annotation_level", "warning"),
        ):
            bad = copy.deepcopy(annotations)
            bad[j][0][key] = val
            with self.assertRaises(ValueError):
                o.crosscheck(jobs, bad.get)


if __name__ == "__main__":
    unittest.main()
