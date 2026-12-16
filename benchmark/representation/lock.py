"""Hash scientific inputs before dispatch and recheck before each stage."""

import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = HERE / "inputs.json"
DEPENDENCIES = {
    "benchmark/representation": "plan.md frame.py decisions.py fixture.py journal.py presentation.py lock.py run.sh test_frame.py records/programs.json",
    "benchmark/unmapped": "judgment.py rewrite.py signals.py primitives.py recipe_guard.py",
    "benchmark/mirror": "programs.py engine.py net_check.py binding.py interconnect.py",
    "benchmark/portability": "flow.py reader.py candidates.py route.tcl read.tcl design.sdc",
    "benchmark/recoding": "infer.py circuits.py",
    "benchmark/gain/records": "programs.json costs.csv",
    "benchmark/split/records": "programs.json costs.csv",
    "scripts": "designs.py screen.py transfer.py ci-toolchain.sh",
    "characterization": "library.py cmos5l.json",
}


def inventory():
    paths = [
        root + "/" + f for root, names in DEPENDENCIES.items() for f in names.split()
    ]
    if len(paths) != len(set(paths)):
        raise ValueError("duplicate dependency")
    return {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in paths
    }


def check(write=False):
    current = inventory()
    body = (json.dumps(current, sort_keys=True, indent=2) + "\n").encode()
    if write:
        with MANIFEST.open("xb") as handle:
            handle.write(body)
    if body != MANIFEST.read_bytes():
        previous = json.loads(MANIFEST.read_bytes())
        raise ValueError(
            "changed input "
            + ", ".join(
                k
                for k in sorted(set(current) | set(previous))
                if current.get(k) != previous.get(k)
            )
        )
    return len(current), hashlib.sha256(body).hexdigest()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    print(*check(cli.parse_args().issue), "registered inputs")
