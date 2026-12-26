"""Two otherwise identical conventional-pair projects at a 78% placement target."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import logic
from .. import stage as original

TOP = original.TOP
SIGNATURE = original.SIGNATURE
CHECKS = original.CHECKS
CASES = original.CASES
ROOT = original.ROOT
HERE = Path(__file__).resolve().parent
PLAN = "b7822021fa9fb0796bda70ec154832309c5491db6f645e213662e60b52c95717"
REGISTERED = "99c7152fb9973183387df5978cb06a1d45c86826"
LOCK = HERE / "registered.json"
MODES = ("carrybase", "carryflipbase")
TARGET = 78


def files(mode):
    require(mode in MODES, "outside the density pair")
    project = original.files(mode)
    key = "src/config.json"
    old = project[key]
    source = '"PL_TARGET_DENSITY_PCT": 76'
    require(old.count(source) == 1, "initial target")
    copy = old.replace(source, '"PL_TARGET_DENSITY_PCT": 78')
    require(
        json.loads(copy) == {**json.loads(old), "PL_TARGET_DENSITY_PCT": TARGET},
        "second input change",
    )
    return {**project, key: copy}


def manifest():
    require(
        digest((HERE / "plan.md").read_bytes()) == PLAN
        and original.manifest() == original.LOCK.read_bytes()
        and digest(original.LOCK.read_bytes()) == logic.LOCK,
        "changed question or base files",
    )
    source = json.loads(original.LOCK.read_bytes())
    inputs = {}
    for mode in MODES:
        prev = source["inputs"][mode]
        keys = {f: digest(body.encode()) for f, body in files(mode).items()}
        require(
            keys.keys() == prev["files"].keys()
            and [k for k, v in keys.items() if v != prev["files"][k]]
            == ["src/config.json"],
            "unpaired inputs",
        )
        inputs[mode] = {
            "files": keys,
            "methods": prev["methods"],
            "target_density": TARGET,
        }
    return formatted(
        {
            "schema": "sv-78-pair-1",
            "top": TOP,
            "plan": PLAN,
            "search": digest((HERE / "search.md").read_bytes()),
            "registration": REGISTERED,
            "original": logic.LOCK,
            "inputs": inputs,
            "physical": False,
            "approved": False,
            "decision": "HOLD",
        }
    )


def write(mode, folder):
    require(LOCK.read_bytes() == manifest(), "modified inputs")
    folder.mkdir(parents=True, exist_ok=False)
    for name, body in files(mode).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(body.encode())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--stage", choices=MODES)
    cli.add_argument("--register", action="store_true", help=argparse.SUPPRESS)
    a = cli.parse_args()
    if a.register:
        with LOCK.open("xb") as f:
            f.write(manifest())
    require(LOCK.read_bytes() == manifest(), "pair manifest")
    print("Two tiles at", TARGET, digest(manifest()), "HOLD")
    if a.stage:
        write(a.stage, ROOT / "build/density78" / a.stage)
