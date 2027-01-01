"""Exercise a live pause, copied damage, resume, replay and the deferred audit."""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

DIR = Path(__file__).resolve().parent
CASE = DIR.parent / "rtl" / "cases" / "mask"
SUPPLIED = None


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def snapshot(where):
    return {
        p.relative_to(where): (p.stat().st_mtime_ns, sha(p))
        for p in where.rglob("*")
        if p.is_file()
    }


class Pressure(unittest.TestCase):
    def call(self, *words, status=0, offline=False):
        env = {**os.environ}
        if offline:
            env["PATH"] = ""
        answer = subprocess.run(
            [sys.executable, "-IB", DIR / "timing.py", *words],
            check=False,
            capture_output=True,
            text=True,
            env=env,
            timeout=3600,
        )
        text = answer.stdout + answer.stderr
        self.assertNotIn("Traceback", text)
        self.assertEqual(answer.returncode, status, text)
        if status == 1:
            self.assertIn("HOLD.", text)
            self.assertNotIn("Request ", text)
        return text

    def test_cli(self):
        with tempfile.TemporaryDirectory(prefix="stress test ") as d:
            base = Path(d)
            target = base / "demo"
            if SUPPLIED:
                shutil.copytree(SUPPLIED, target)
            else:
                start = self.call(
                    "solve",
                    target,
                    *(CASE / f"{n}.sv" for n in ("Loop", "Tree", "Packed")),
                    "--steps",
                    "2",
                    status=2,
                )
                self.assertEqual(start.count("Request "), 2)
            folder = target / "routes"
            token = sha(folder / "plan.json")
            initial = snapshot(target)
            self.assertEqual(2, len(list(folder.rglob("route.sdf"))))
            check = self.call(
                "check", target, "--expect", token, status=2, offline=True
            )
            self.assertIn("Verified open select prefix 2 next Packed 17", check)
            self.call("select", target, "--expect", "a" * 64, status=1)
            self.call("audit", target, status=1)
            self.assertEqual(initial, snapshot(target))
            for rel in (
                "trail/select-0002.json",
                "select/0001/timing.json",
                "select/0002/receipt",
                "select/0002/route.sdf",
                "select/0002/placed.json",
                "select/0002",
                "plan.json",
            ):
                with self.subTest(path=rel):
                    duplicate = base / ("copy-" + rel.replace("/", "-"))
                    shutil.copytree(target, duplicate)
                    item = duplicate / "routes" / rel
                    item.rename(duplicate / "original")
                    if rel.endswith("placed.json"):
                        item.write_bytes(
                            (folder / "select/0001/placed.json").read_bytes()
                        )
                    if rel == "plan.json":
                        item.write_bytes(
                            (folder / rel).read_bytes().replace(b"    97\n", b"    7\n")
                        )
                        self.assertNotEqual(sha(item), token)
                    original = snapshot(duplicate)
                    self.call("check", duplicate, status=1, offline=True)
                    self.call("select", duplicate, status=1)
                    self.assertEqual(original, snapshot(duplicate))
            answer = self.call("select", target, "--expect", token)
            self.assertIn("Certified Loop", answer)
            self.assertEqual(answer.count("Request "), 3)
            selected = snapshot(target)
            self.assertEqual(initial, {k: selected[k] for k in initial})
            self.assertIn("minimum proof 5", answer)
            self.call("check", target, offline=True)
            extra = self.call("audit", target, "--steps", "1", status=2)
            self.assertEqual(extra.count("Request "), 1)
            self.call("check", target, offline=True, status=2)
            final = self.call("audit", target)
            self.assertIn("Certified Loop", final)
            self.assertEqual(final.count("Request "), 3)
            last = snapshot(target)
            self.assertEqual(selected, {k: last[k] for k in selected})
            self.assertEqual(9, len(list(folder.rglob("timing.json"))))
            self.call("check", target, "--expect", token, offline=True)
            self.call("audit", target, "--expect", token, offline=True)
            self.assertEqual(last, snapshot(target))
            last_report = folder / "audit/0004/timing.json"
            last_report.rename(base / "last")
            self.call("check", target, status=1)
            self.call("audit", target, status=1)
            self.assertFalse(last_report.exists())
            print(
                "Verified live 2+3 selection and 1+3 audit, no replacement of damaged records."
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--paused-mask", type=Path)
    args, rest = cli.parse_known_args()
    SUPPLIED = args.paused_mask
    unittest.main(argv=[sys.argv[0], *rest])
