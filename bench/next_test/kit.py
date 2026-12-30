"""Replay one locally produced comparison kit. Never execute the archived code."""

import io
import json
import shlex
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def require(condition):
    if not condition:
        raise ValueError("comparison kit failed")


def verify(raw):
    require(len(raw) <= 34000000)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = {"menu.csv", "proof.json", "readme.txt", "check.py", "notes.csv"}
        require(set(z.namelist()) == names and len(z.namelist()) == len(names))
        require(
            all(i.compress_type == 0 and i.file_size < 32000000 for i in z.infolist())
        )
        require(z.testzip() is None)
        require(z.read("check.py") == (HERE / "check.py").read_bytes())
        doc = json.loads(z.read("proof.json"))
        p = doc.get("original", doc)["problem"]
        (command,) = [
            s
            for s in z.read("readme.txt").decode().splitlines()
            if s.startswith("python3 ")
        ]
        args = shlex.split(command)
        require(
            args
            == [
                "python3",
                "-IB",
                "check.py",
                "--limit",
                str(p["limit"]),
                "--errors",
                str(p["errors"]),
                "--losses",
                str(p["losses"]),
                "--notes",
                "notes.csv",
                "menu.csv",
                "proof.json",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            for name in ["proof.json", "menu.csv", "notes.csv"]:
                (Path(tmp) / name).write_bytes(z.read(name))
            result = subprocess.run(
                [sys.executable, "-IB", str(HERE / "check.py"), *args[3:]],
                cwd=tmp,
                timeout=120,
                capture_output=True,
                check=False,
            )
            require(result.returncode == (2 if doc.get("status") == "limited" else 0))
            print(result.stdout.decode().strip())


if __name__ == "__main__":
    verify(sys.stdin.buffer.read(34000001))
