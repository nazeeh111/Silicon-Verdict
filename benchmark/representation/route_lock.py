"""Verify the public predictions and predeclared scoring code before layout."""

import argparse
import hashlib
import json
from pathlib import Path

import lock

ROOT = Path(__file__).resolve().parent
PIN = ROOT / "routing-inputs.json"
FORECAST = "40710615b02615c03d79d0ec41f90814c8300d9a2a7cacabff5fb8046becbb77"
PREPARATION = {
    "inputs.json": "3ccab22a88e051f0a4d636c5414412a3b1d06e36436f6c240b554fddb718fa8e",
    "records/programs.json": "a5fbd4ff9ed364f993426b47ff0b7bf2e7ca50d800f1ca200ffcefce0844090c",
    "records/dispatch.json": "8788c9d468c74a61433ebef12cb8f4f148d23b02bc07b537e1a651d3c901a9d3",
    "records/map-receipt.json": "de5dcf161dbb4f4438f21524ce6ae8236bc96054fd5467719ffdbf6841bb8f69",
    "records/map.json": "663c383e30b31d48dd3d37e1a5f22494adecd70a6dc0ac3f46c935a5958a392f",
    "records/forecast.json": FORECAST,
}
SCRIPTS = (
    "schedule.py",
    "route_lock.py",
    "scoreboard.py",
    "verdict.py",
    "test_scoreboard.py",
    "evidence.py",
)


def verify(issue=False):
    lock.check()
    files = {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
        for name in (*PREPARATION, *SCRIPTS)
    }
    for source, digest in PREPARATION.items():
        if files[source] != digest:
            raise ValueError("different frozen input " + source)
    data = (json.dumps(files, indent=2, sort_keys=True) + "\n").encode()
    if issue:
        with PIN.open("xb") as out:
            out.write(data)
    if PIN.read_bytes() != data:
        raise ValueError("changed route protocol")
    return hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    print(verify(cli.parse_args().issue), "pre-layout records")
