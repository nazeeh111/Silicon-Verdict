"""A fresh RTL case through the actual CLI, including interruption and damage."""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent
MOD = """module gap(input [6:0] left, right, output [6:0] distance, output in_band);
{}
assign in_band = distance < 7'd15;
endmodule
"""


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root):
    return {
        p.relative_to(root): (p.stat().st_mtime_ns, digest(p))
        for p in root.rglob("*")
        if p.is_file()
    }


class ThroughRunner(unittest.TestCase):
    def invoke(self, *words, rc=0, offline=False):
        environment = dict(os.environ)
        if offline:
            environment["PATH"] = ""
        result = subprocess.run(
            [sys.executable, "-IB", BASE / words[0], *words[1:]],
            capture_output=True,
            env=environment,
            text=True,
            timeout=1800,
            check=False,
        )
        log = result.stdout + result.stderr
        self.assertNotIn("Traceback", log, log)
        self.assertEqual(result.returncode, rc, log)
        if rc == 1:
            self.assertTrue("ABSTAIN." in log or "REJECTED." in log, log)
            self.assertNotIn("Running ", log)
        return log

    def test_compare_resume_and_audit(self):
        with tempfile.TemporaryDirectory(prefix="rtl resume ") as tmp:
            root = Path(tmp)
            direct, borrow = (root / f"{k}.sv" for k in ("Direct", "Borrow"))
            direct.write_text(
                MOD.format("assign distance = left >= right ? left-right : right-left;")
            )
            borrow.write_text(
                MOD.format("""
wire [7:0] delta = {1'b0,left} - {1'b0,right};
assign distance = delta[7] ? -delta[6:0] : delta[6:0];
""")
            )
            case = root / "job directory"
            first = self.invoke(
                "run.py",
                "solve",
                case,
                direct,
                borrow,
                "--top",
                "gap",
                "--seeds",
                "3,41,7",
                "--steps",
                "2",
                rc=2,
            )
            self.assertEqual(first.count("Running select "), 2)
            self.assertFalse((case / "select.json").exists())
            receipt = digest(case / "freeze.json")
            original = inventory(case)
            for op in ("check", "select", "audit"):
                self.invoke(
                    "run.py", op, case, "--expect", "f" * 64, rc=1, offline=True
                )
            state = self.invoke(
                "run.py", "check", case, "--expect", receipt, offline=True
            )
            self.assertIn("select unsealed. Verified 2 jobs. Next ", state)
            self.assertEqual(inventory(case), original)
            for name, path in [
                ("bad-map", "Borrow/map.json"),
                ("lost-ticket", "trail/select-0001.json"),
                ("missing-report", "select/0002/timing.json"),
                ("copied-report", "select/0002/answer.json"),
                ("orphan-table", "select.csv"),
                ("premature", "audit.csv"),
            ]:
                with self.subTest(name=name):
                    folder = root / name
                    shutil.copytree(case, folder)
                    file = folder / path
                    if name == "copied-report":
                        file.write_bytes(
                            (folder / "select/0001/answer.json").read_bytes()
                        )
                    elif name in {"lost-ticket", "missing-report"}:
                        file.rename(folder / "saved-original")
                    else:
                        file.write_bytes(b"{}\n")
                    changed = inventory(folder)
                    self.invoke("run.py", "check", folder, rc=1, offline=True)
                    self.invoke("run.py", "select", folder, rc=1)
                    self.assertEqual(changed, inventory(folder))
            # Simulate a crash after a completed tool run but before writing
            # the final answer. Only the answer may be restored.
            done = root / "interrupted"
            shutil.copytree(case, done)
            answer = done / "select/0002/answer.json"
            saved = root / "simulated-write"
            answer.rename(saved)
            self.invoke("run.py", "check", done, rc=1, offline=True)
            self.assertFalse(answer.exists())
            before = inventory(done)
            resumed = self.invoke("run.py", "select", done, "--steps", "0", rc=2)
            self.assertNotIn("Running ", resumed)
            after = inventory(done)
            self.assertEqual(after.pop(answer.relative_to(done))[1], digest(saved))
            self.assertEqual(before, after)
            select = self.invoke("run.py", "select", case, "--expect", receipt)
            chosen = inventory(case)
            self.assertEqual(original, {k: chosen[k] for k in original})
            selected = len(list((case / "select").glob("*/timing.json")))
            self.assertEqual(select.count("Running select "), selected - 2)
            self.invoke("readback.py", case, "--expect", receipt, offline=True)
            self.invoke("readback.py", case, "--expect", "f" * 64, rc=1, offline=True)
            self.invoke("readback.py", case, "--audit", rc=1, offline=True)
            self.assertEqual(chosen, inventory(case))
            audit = self.invoke("run.py", "audit", case, "--expect", receipt)
            self.assertEqual(6, selected + audit.count("Running audit "))
            self.assertEqual(6, len(list(case.rglob("timing.json"))))
            final = inventory(case)
            self.assertEqual(chosen, {k: final[k] for k in chosen})
            self.invoke("readback.py", case, "--audit", offline=True)
            for op in ("check", "select", "audit"):
                self.invoke("run.py", op, case, "--expect", receipt, offline=True)
            self.assertEqual(final, inventory(case))
            print(
                "gap route receipts",
                selected,
                "+",
                6 - selected,
                "through audit",
                receipt,
            )
            (case / "trail/select-0010.json").write_text("{}")
            self.invoke("readback.py", case, "--audit", rc=1, offline=True)
            self.invoke("run.py", "check", case, rc=1, offline=True)


if __name__ == "__main__":
    unittest.main()
