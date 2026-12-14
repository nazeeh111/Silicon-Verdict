"""Reproduce only the fixed practice vehicle using its recorded generator inputs."""

import argparse
import json
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]
HISTORICAL = {"NOTICE": "NOTICE", "bench/reduce.py": "reduce.py.txt",
              "bench/protocol.md": "protocol.md.txt", "bench/model.py": "model.py.txt",
              "bench/trace.py": "trace.py.txt"}
COMMITMENT = "3d8b50753396a14f008371e5872e4cea0702ed1e9ee02453b70a631df6e668fc"
VEHICLE = "14e7d06deda424f117a262f2c273a2af791eab023b7d1010928d7bea976bf0fb"


def require(ok, what):
    if not ok:
        raise ValueError(what)


def inputs():
    raw = (BASE / "roster/roster.json").read_bytes()
    require(sha256(raw).hexdigest() == COMMITMENT, "practice roster")
    manifest = json.loads(raw)
    require(
        manifest["role"] == "practice"
        and manifest["commit"] == "6ae2cb499865365baaec0fc3ea4990bb7181ec32",
        "generator origin",
    )
    for name, key in manifest["inputs"].items():
        origin = (
            (BASE / "original" / HISTORICAL[name])
            if name in HISTORICAL
            else (ROOT / name)
        )
        data = origin.read_bytes()
        require(sha256(data).hexdigest() == key, "different historical source " + name)
        yield name, data


def build(dest):
    require(not dest.exists(), "use a new project directory")
    saved = (BASE / "vehicle.json").read_bytes()
    require(sha256(saved).hexdigest() == VEHICLE, "vehicle receipt")
    work = ROOT / "build"
    work.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=work, ignore_cleanup_errors=True) as t:
        folder = Path(t)
        for name, data in inputs():
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        subprocess.run(
            [
                sys.executable,
                "-B",
                "benchmark/vehicle.py",
                "build",
                "--roster",
                BASE / "roster",
                "--commitment",
                COMMITMENT,
                "--beacon",
                "31".zfill(64),
                "--out",
                dest.resolve(),
            ],
            cwd=folder,
            check=True,
            timeout=300,
        )
    require((dest / "vehicle.json").read_bytes() == saved, "different practice vehicle")
    for name, key in json.loads(saved)["checks"].items():
        require(
            sha256((dest / name).read_bytes()).hexdigest() == key,
            "wrong generated member " + name,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    build(cli.parse_args().out)
