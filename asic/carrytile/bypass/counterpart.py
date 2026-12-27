"""Generate the six missing cells of the density by control comparison."""

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from manufacturing.records import digest, formatted, require

from .. import stage
from . import design, project, routed

LOCK = design.HERE / "crossed.json"
STUDY = design.HERE / "crossed.md"
ORDERS = ("carrytile", "carryfliptile")
LABELS = ("ff", "tt", "ss")
CASES = ("d82", "76-tagged", "76-matched")
MODES = tuple(f"{order}-{case}" for case in CASES for order in ORDERS)
# In the order (D at 76, tagged at 82, matched at 82), in fs.
SEEN = {
    "carrytile": {
        "ff": [-446051, 118291, 80853],
        "tt": [-672827, 148340, 99668],
        "ss": [-1066468, 257771, 151161],
    },
    "carryfliptile": {
        "ff": [128096, 351243, 148617],
        "tt": [206129, 456694, 216317],
        "ss": [375976, 624844, 354824],
    },
}
TIMING = {
    "carrytile": "9328216c6ce0f26191be4718a60b48df5e63a791",
    "carryfliptile": "aab9653e4e25e1507b2595b47b1a892ef23e55bd",
}


def split(mode):
    require(mode in MODES, "unknown counterpart")
    order, case = mode.split("-", 1)
    return order, case


def forecast(case, x, y, z):
    require(case in CASES and all(type(v) is int for v in (x, y, z)), "invalid gap")
    index = CASES.index(case)
    control = (x, y, z)[index]
    placement = (y, x, z + x - y)[index]
    return {
        "original": 2 * x,
        "control": 2 * control,
        "placement": 2 * placement,
        "midpoint": control + placement,
    }


def parent(mode):
    order, case = split(mode)
    return (
        (stage, order, 82) if case == "d82" else (project, order + "-" + case[3:], 76)
    )


def files(mode):
    root, key, desired = parent(mode)
    raw = root.files(key)
    source = json.loads(root.LOCK.read_bytes())["inputs"][key]["files"]
    require(
        {n: digest(v.encode()) for n, v in raw.items()} == source,
        "changed parent files",
    )
    config = "src/config.json"
    old = raw[config]
    field = "PL_TARGET_DENSITY_PCT"
    initial = json.loads(old)[field]
    require({initial, desired} == {76, 82}, "unexpected starting density")
    new = stage.replace(old, f'"{field}": {initial}', f'"{field}": {desired}')
    require(
        json.loads(new) == {**json.loads(old), field: desired}
        and len(old) == len(new)
        and sum(a != b for a, b in zip(old, new, strict=True)) == 2,
        "intervention",
    )
    return {**raw, config: new}


def manifest():
    require(digest(project.LOCK.read_bytes()) == routed.LOCK, "E registration")
    inputs = {}
    for mode in MODES:
        order, case = split(mode)
        root, key, desired = parent(mode)
        current = files(mode)
        inputs[mode] = {
            "parent": key,
            "target_density": desired,
            "methods": [stage.PROGRAMS[j] for j in stage.methods(order)],
            "files": {n: digest(v.encode()) for n, v in current.items()},
            "gate_signature": root.SIGNATURE,
            "forecast_twice_fs": {c: forecast(case, *SEEN[order][c]) for c in LABELS},
        }
    return formatted(
        {
            "schema": "sv-control-density-1",
            "top": project.TOP,
            "plan": digest(STUDY.read_bytes()),
            "parent_projects": routed.LOCK,
            "previous_gaps_fs": SEEN,
            "e_timing_archive_commits": TIMING,
            "inputs": inputs,
            "physical": False,
            "approved": False,
            "decision": "HOLD",
        }
    )


def specification(mode):
    root, _, _ = parent(mode)
    return SimpleNamespace(
        LOCK=LOCK,
        manifest=manifest,
        files=files,
        PLAN=digest(STUDY.read_bytes()),
        CHECKS=root.CHECKS,
        CASES=root.CASES,
        SIGNATURE=root.SIGNATURE,
    )


def write(mode, folder):
    require(LOCK.read_bytes() == manifest(), "crossed inputs")
    require(folder.absolute() == folder.resolve(), "output path")
    folder.mkdir(exist_ok=False, parents=True)
    for name, text in files(mode).items():
        path = folder / name
        design.write(path.parent, {path.name: text.encode()})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    task = cli.add_mutually_exclusive_group()
    task.add_argument("--register", action="store_true")
    task.add_argument("--stage", choices=MODES)
    cli.add_argument("--out", type=Path, default=stage.ROOT / "build/counterpart")
    args = cli.parse_args()
    data = manifest()
    if args.register:
        design.write(LOCK.parent, {LOCK.name: data})
    require(data == LOCK.read_bytes(), "crossed inputs")
    if args.stage:
        write(args.stage, args.out / args.stage)
    print("Six additional layouts", digest(data), "HOLD")
