"""Pin only the files used to issue and evaluate this experiment."""

import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN = HERE / "inputs.json"


def current():
    issued = ROOT / "benchmark/representation"
    files = [
        HERE / n
        for n in (
            "plan.md",
            "policy.py",
            "capture.py",
            "cohort.py",
            "freeze_cutoff.py",
            "run.sh",
            "test_policy.py",
            "records/programs.json",
            "records/training.json",
        )
    ]
    files.extend(
        issued / n
        for n in (
            "recovery.py",
            "repeats.py",
            "inputs.json",
            "routing-inputs.json",
            "records/attempts.json",
        )
    )
    for name in ("inputs.json", "routing-inputs.json"):
        source = ROOT if name == "inputs.json" else issued
        files.extend(source / k for k in json.loads((issued / name).read_bytes()))
    return {
        x.relative_to(ROOT).as_posix(): hashlib.sha256(x.read_bytes()).hexdigest()
        for x in sorted(set(files))
    }


def verify(issue=False):
    body = (json.dumps(current(), sort_keys=True, indent=2) + "\n").encode()
    if issue:
        with PIN.open("xb") as out:
            out.write(body)
    if PIN.read_bytes() != body:
        raise ValueError("registered dependency changed")
    return hashlib.sha256(body).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issue", action="store_true")
    print(verify(parser.parse_args().issue), "cutoff study inputs")
