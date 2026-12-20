"""Read the four portable post-fill network certificates from Git.

The portable graph never enters the default working tree. Receipts are
small, and each network can be recomputed without retaining a second copy.
"""

import argparse
import json

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import carry, check_carry

PINS = {
    "carryspan": [
        "50609152365",
        "642f3e79e941af38d2dda65bdc9c6152b294a29f",
        "68e5732199ea704b4a10232685311807c417be8be24df9306002bfab99920b12",
        5033385,
        "2cebdd0ae3592fc8413310d7ac3888819d46c6a3897638468f837c9f553ad2ca",
    ],
    "carryflipspan": [
        "50609162178",
        "f971ea773dd5e668e9aa974bbb8f794acb2a0891",
        "8536ab7b61a95b39344b820a8885c2e19651ccc2a21e3f09f2f3c85b7dafaf08",
        5040507,
        "93d5b4cd0a082a5f481815adc18ac3005cdee19fcab7e8606bc8ff70662efa91",
    ],
    "carryspace": [
        "50609191791",
        "8d5e89e790e282e6db2e8b021e364d0614bd15f6",
        "fd9584ca89fa902d5412b733e4150b5240e269cc38ac6a3f45f62f1cdc4efc8c",
        8387158,
        "258c3e9667b362c3367db21331914191109f31c57f242a782692f6e85e50dca7",
    ],
    "carryflipspace": [
        "50609204361",
        "20c25e5cc45c780ad7b953da9d6642b2a7e213ca",
        "a1335836ec92b349809728396bb1758cc54c7faa0309f40e0fbbf052ca69742b",
        8333596,
        "3b47c45b3a97e1dbe3f1c6e579113b897614ffe730a019819f282176dae3c88d",
    ],
}
JOB = "feedback-carry-verify-load"
SOURCE = "f258209854d0a9efe06f3cd65ca3c5e47e762b87"


def load(mode, record=False, raw=False, fetch=False):
    run, sha, manifest, size, h = PINS[mode]
    key = carry.PREFIX + mode + "/network.json"
    p = check_carry.STORE / mode / "network-receipt.json"
    if record:
        pin, files = archives.seal(run, sha, JOB)
    else:
        pin = json.loads(p.read_bytes())
    info = archives.check(pin, JOB)
    require(
        pin["pin"] == {"run": run, "commit": sha, "manifest_sha256": manifest}
        and info["head_sha"] == SOURCE
        and info["files"] == {key: h},
        "unregistered network",
    )
    if raw or fetch or record:
        if not record:
            files = archives.raw(pin, JOB, fetch)
        data = files[key]
        require(len(data) == size and digest(data) == h, "network digest")
        obj = json.loads(data)
        require(
            obj["mode"] == mode
            and obj["schema"] == "sv-carry-loads-1"
            and obj["physical"] is obj["approved"] is False
            and obj["plan"] == carry.PLAN,
            "incorrect projection",
        )
    if record:
        if not p.exists():
            with p.open("xb") as target:
                target.write(formatted(pin))
        require(p.read_bytes() == formatted(pin), "different retained receipt")
    return obj if raw or fetch or record else None


def check(mode, record=False, raw=False, fetch=False, solve=False):
    projected = load(mode, record, raw or solve, fetch)
    files = check_carry.load(mode, fetch=fetch, raw=raw)
    summary = check_carry.verify(mode, files)
    if projected is not None:
        require(
            len(projected["membership"]["paths"]) == summary["paths"]
            and len(projected["mapping"]) == summary["nodes"]
            and projected["source"] == summary["source"]
            and set(projected["models"]) == set(carry.MODELS),
            "source disagreement",
        )
    if solve:
        pnl, receipt, info = carry.source(mode, fetch)
        require(
            carry.solve(mode, projected, pnl, info, receipt) == files,
            "reduction changed",
        )
    return summary


def main(record=False, raw=False, fetch=False, solve=False):
    counts = {"higher": 0, "lower": 0, "equal": 0}
    for mode in PINS:
        result = check(mode, record, raw, fetch, solve)
        for k, value in result["populations"]["data"]["directions"].items():
            counts[k] += value
    print("Layout-specific data wires", sum(counts.values()), counts)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument(
        "--raw", action="store_true", help="open the four local archived Git objects"
    )
    cli.add_argument(
        "--fetch", action="store_true", help="retrieve missing public evidence"
    )
    cli.add_argument(
        "--solve",
        action="store_true",
        help="recompute sparse and exact charge solutions",
    )
    main(**vars(cli.parse_args()))
