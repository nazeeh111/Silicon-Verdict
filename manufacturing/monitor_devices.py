"""Compare the two Johnson prototypes at transistor level before and after dummy metal."""

import argparse
import json
from pathlib import Path
import shutil

from . import monitor, calibration_devices as devices, calibration_fill as fill
from .records import digest, require

PLAN = monitor.STORE / "rules.md"
POLICY = "b0bbd4ef7ccaabeded3b388c7c12f13da7071b58bdd533aca7065690fa67c73b"
WORK = monitor.ROOT / "build/monitor-devices"
PUBLISH = WORK / "reports"
PROFILES = ("monitor_calibration", "monitor_later")
FILES = (*devices.FILES, *fill.NAMES)


def compare(item, saved, full):
    if item.name == "density.json" and not full:
        # Geometry-only runs cannot reproduce the two external checks.
        data = json.loads(saved.read_bytes())
        for key in ("lvs", "rules"):
            del data["diagnostic"][key]
        require(json.loads(item.read_bytes()) == data, "different fill geometry")
    else:
        require(item.read_bytes() == saved.read_bytes(), "different " + item.name)


def build(pdk=None, fetch=False):
    require(digest(PLAN.read_bytes()) == POLICY, "different device plan")
    for key in PROFILES:
        name = key.removeprefix("monitor_")
        source, inputs = monitor.inspect(name, fetch)
        require(
            source["monitor"] == "johnson"
            and source["diagnostic_only"] is True
            and source["physical"] is False,
            "unexpected layout",
        )
        work = WORK / key
        published = monitor.STORE / name / "devices"
        ref = devices.build_single(key, source, inputs, work, published, pdk, fetch)
        diagnostic = fill.reproduce(
            source, inputs, work / "diagnostic", key, PLAN, ref, pdk
        )
        destination = PUBLISH / key
        destination.mkdir(exist_ok=False, parents=True)
        for folder in (ref, diagnostic):
            for item in sorted(folder.glob("*.json")):
                require(
                    item.stem in FILES and not (destination / item.name).exists(),
                    "wrong diagnostic object",
                )
                if (published / item.name).is_file():
                    compare(item, published / item.name, pdk is not None)
                shutil.copyfile(item, destination / item.name)
        actual = {v.stem for v in destination.iterdir()}
        expected = (
            set(FILES) if pdk else {"inventory", "bound", "density", "rectangles"}
        )
        require(actual == expected, "missing results")
        print(name, len(actual), "reports. HOLD.", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--pdk", type=Path, help="pinned IHP libraries and decks for complete run"
    )
    args = cli.parse_args()
    build(args.pdk.resolve() if args.pdk else None, args.fetch)
