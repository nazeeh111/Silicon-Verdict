"""Freeze both 82% placements before opening either physical design run."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import stage as original
from ..density78 import delivery as repeat
from ..density78 import stage as previous

TOP, ROOT = original.TOP, original.ROOT
SIGNATURE, CHECKS, CASES = original.SIGNATURE, original.CHECKS, original.CASES
MODES = previous.MODES
HERE = Path(__file__).resolve().parent
LOCK = HERE / "registered.json"
TARGET = 82
PLAN = "ea9bffd9841e0000202ff7143a515e628b3925aeae043d78253f90b35a9efdca"
REGISTERED = "94523ad07d4f131982aacbadda9b81e2dde52a19"


def files(mode):
    require(mode in MODES, "outside conventional pair")
    raw = original.files(mode)
    key = "src/config.json"
    text = raw[key]
    value = '"PL_TARGET_DENSITY_PCT": 76'
    require(text.count(value) == 1, "initial setting")
    target = text.replace(value, '"PL_TARGET_DENSITY_PCT": 82')
    require(
        json.loads(target) == {**json.loads(text), "PL_TARGET_DENSITY_PCT": TARGET},
        "incorrect target",
    )
    return {**raw, key: target}


def manifest():
    body = previous.manifest()
    require(
        digest((HERE / "plan.md").read_bytes()) == PLAN
        and digest(body) == repeat.LOCK
        and body == previous.LOCK.read_bytes(),
        "changed registration",
    )
    old = json.loads(body)
    rows = {}
    for mode, prior in old["inputs"].items():
        keys = {k: digest(text.encode()) for k, text in files(mode).items()}
        require(
            keys.keys() == prior["files"].keys()
            and [n for n, v in keys.items() if prior["files"][n] != v]
            == ["src/config.json"],
            "not matched",
        )
        rows[mode] = {
            "files": keys,
            "methods": prior["methods"],
            "target_density": TARGET,
        }
    return formatted(
        {
            "schema": "sv-82-pair-1",
            "plan": PLAN,
            "registration": REGISTERED,
            "previous": repeat.LOCK,
            "original": old["original"],
            "search": old["search"],
            "top": TOP,
            "inputs": rows,
            "physical": False,
            "approved": False,
            "decision": "HOLD",
        }
    )


def write(mode, folder):
    require(manifest() == LOCK.read_bytes(), "stale experiment")
    folder.mkdir(parents=True, exist_ok=False)
    for name, text in files(mode).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(text.encode())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--register", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--stage", choices=MODES)
    a = p.parse_args()
    data = manifest()
    if a.register:
        with LOCK.open("xb") as f:
            f.write(data)
    require(data == LOCK.read_bytes(), "stale manifest")
    print("Both orders", TARGET, digest(data), "HOLD")
    if a.stage:
        write(a.stage, ROOT / "build/density82" / a.stage)
