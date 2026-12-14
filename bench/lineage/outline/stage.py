"""Freeze or restore the later practice design with the sole change of tile geometry."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing import monitor as catalog
from manufacturing.records import digest, formatted, require

from .. import monitor
from ..pulses import replay
from ..stored import inventory

ROOT = Path(__file__).resolve().parent
PLAN = "4407c785aeb9a05961360325f3c1813a67f0eaa83941e095b99f0f07b3354527"
SIZES = {
    "1x2": (202080, 313740),
    "2x1": (419520, 154980),
    "3x1": (636960, 154980),
    "2x2": (419520, 313740),
    "4x1": (854400, 154980),
}
NEW = tuple(SIZES)[1:]
SOURCE = "cecffc11e4b5c896f5690c5b513ca64ddd75f418d2ac0330bcf1c604487679f6"
REGISTRY = ROOT / "probes.json"
LOCK = "7a7e29e3a08e3217b714aa40455591fe749f784d6a2258f5c5b12c4c00dfbfb9"


def templates():
    require(digest((ROOT / "plan.md").read_bytes()) == PLAN, "changed area plan")
    v = catalog.source("later")
    require(digest(formatted(v)) == SOURCE, "not the Johnson practice circuit")
    info = (monitor.ROOT / "info.yaml").read_bytes()
    require(
        digest(info) == v["checks"]["info.yaml"] and info.count(b'tiles: "1x2"') == 1,
        "unknown design geometry",
    )
    return v, info


def metadata(info, shape):
    require(shape in SIZES, "unknown outline")
    return info.replace(b'tiles: "1x2"', f'tiles: "{shape}"'.encode())


def probes():
    v, info = templates()
    prev = replay.plans()[0]["later"]
    revised = inventory.locked()["later"]
    trials = {}
    for k, row in sorted(prev["comparisons"].items()):
        selected = dict(row["chosen"], stored=revised["comparisons"][k]["stored"])
        require(set(selected) == set(inventory.METHODS), "different methods")
        trials[k] = {
            name: {
                "lanes": row["lanes"],
                "order": item["prediction"]["order"],
                "stimulus": item["stimulus"],
                **{field: item[field] for field in ("initial", "output", "flipped")},
            }
            for name, item in selected.items()
        }
    require(len(trials) == 4, "unexpected tasks")
    designs = {}
    for shape, wh in SIZES.items():
        n = int(shape[0]) * int(shape[2])
        updated = metadata(info, shape)
        changes = {**v["checks"], "info.yaml": digest(updated)}
        designs[shape] = {
            "footprint_nm": list(wh),
            "tiles": n,
            "three_kit_estimate_eur": 945 + 80 * n,
            "checks": changes,
        }
    return {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "plan": PLAN,
        "source": SOURCE,
        "prior": replay.LOCK,
        "stored": inventory.LOCK,
        "designs": designs,
        "cases": trials,
    }


def locked():
    raw = REGISTRY.read_bytes()
    require(digest(raw) == LOCK and formatted(probes()) == raw, "changed trial list")
    return json.loads(raw)


def verify(folder, shape):
    checks = locked()["designs"][shape]["checks"]
    require(set(checks) == set(monitor.FILES), "wrong source set")
    for name, key in checks.items():
        require(digest((folder / name).read_bytes()) == key, "unverified input " + name)
    require(
        (folder / "diagnostic.json").read_bytes() == formatted(templates()[0]),
        "replaced procedure",
    )


def stage(folder, shape):
    require(
        shape in NEW and not folder.exists(),
        "select one new shape and use a fresh folder",
    )
    inputs = locked()["designs"][shape]
    monitor.create("later", folder)
    old = (folder / "info.yaml").read_bytes()
    require(old == templates()[1], "source info")
    (folder / "info.yaml").write_bytes(metadata(old, shape))
    verify(folder, shape)
    print(
        shape,
        "dimensions in nm",
        inputs["footprint_nm"],
        "held selections",
        24,
        "practice only",
        flush=True,
    )
    return folder


def self_test():
    book = locked()
    work = monitor.ROOT / "build"
    work.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=work, ignore_cleanup_errors=True) as d:
        project = stage(Path(d) / "chip", NEW[0])
        for shape in SIZES:
            data = metadata(templates()[1], shape)
            (project / "info.yaml").write_bytes(data)
            verify(project, shape)
            print(shape, book["designs"][shape]["checks"]["info.yaml"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--stage", choices=NEW)
    args = p.parse_args()
    if args.write:
        data = formatted(probes())
        with REGISTRY.open("xb") as f:
            f.write(data)
        print(digest(data))
    elif args.stage:
        stage(monitor.ROOT / "build/outline", args.stage)
    elif args.verify:
        self_test()
    else:
        print(len(locked()["designs"]), "shapes on 24 registered selections. HOLD.")
