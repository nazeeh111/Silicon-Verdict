"""Four register-identical one-tile projects. Only the bypass data pickoff moves."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import stage as common
from ..bypass.design import write
from ..encoded.layout import stage as original
from . import forecast as f

HERE = f.HERE
LOCK = HERE / "projects.json"
PARENT = "c77d78774739f35e937f099fa32d73d13d4e4daf3a9be60a7a3535bb6319af7d"


def split(mode):
    require(mode in f.MODES, "unregistered arm")
    return f.MODES[mode]


def files(mode):
    base, pick = split(mode)
    key = base + "-f8"
    raw = original.LOCK.read_bytes()
    require(digest(raw) == PARENT, "baseline source identity")
    old = json.loads(raw)["inputs"][key]
    data = original.files(key)
    require({k: digest(v) for k, v in data.items()} == old["files"], "baseline changed")

    def change(name, before, after):
        data[name] = common.replace(data[name].decode("utf-8"), before, after).encode(
            "utf-8"
        )

    change(
        "src/project.v",
        "assign delayed_copy=branch && setting[7];",
        f"assign delayed_copy=tap[{pick}] && setting[7];",
    )
    change("src/project.v", "bypass_gate(.A(branch),", f"bypass_gate(.A(tap[{pick}]),")
    change("info.yaml", "Silicon Verdict " + key, "Silicon Verdict " + mode)
    change("docs/info.md", "# Version F. " + key, "# Direct bypass. " + mode)
    change(
        "docs/info.md",
        "The branch buffer follows stage 112.",
        f"The arithmetic buffer follows stage 112. The bypass gate takes its input directly from stage {pick}. The unchanged status and sum cannot identify the tap. Verify the GDS and pin map against the independent layout receipt.",
    )
    require(
        data["src/project.v"].count(b"bypass_gate(") == 1
        and data["src/project.v"].count(b"carry_branch(.A(tap[112])") == 1,
        "branch inventory",
    )
    return data


def manifest():
    record = f.locked()
    require(record["advance"] == 4, "selection")
    inputs = {}
    for mode, (base, pick) in f.MODES.items():
        sources = files(mode)
        inputs[mode] = {
            "direct_bypass_stage": pick,
            "width": 8,
            "methods": [common.PROGRAMS[i] for i in common.methods(base)],
            "files": {k: digest(v) for k, v in sources.items()},
        }
    return formatted(
        {
            "schema": "sv-early-designs-1",
            "plan": record["plan"],
            "parent": PARENT,
            "forecast": digest(f.LOCK.read_bytes()),
            "approved": False,
            "physical": False,
            "decision": "HOLD",
            "measurements": 0,
            "signature": original.SIGNATURE,
            "arithmetic_stage": 112,
            "top": original.TOP,
            "inputs": inputs,
        }
    )


def verify():
    record = LOCK.read_bytes()
    require(record == manifest(), "registration mismatch")
    return json.loads(record)["inputs"]


def stage(mode, dest):
    spec = verify()[mode]
    require(
        dest.absolute() == dest.resolve() and not dest.exists(), "fresh staging folder"
    )
    for key, data in files(mode).items():
        d = dest / key
        write(d.parent, {d.name: data})
    require(
        {
            str(p.relative_to(dest)): digest(p.read_bytes())
            for p in dest.rglob("*")
            if p.is_file()
        }
        == spec["files"],
        "staged bytes",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_mutually_exclusive_group()
    cmd.add_argument("--register", action="store_true")
    cmd.add_argument("--stage", choices=f.MODES)
    cli.add_argument("--out", type=Path, default=common.ROOT / "build/early")
    args = cli.parse_args()
    if args.register:
        write(HERE, {LOCK.name: manifest()})
    if args.stage:
        stage(args.stage, args.out / args.stage)
    else:
        verify()
    print(digest(LOCK.read_bytes()), "direct bypass designs, HOLD")
