"""Independent post-screen repair attempts, with all functional inputs fixed."""

import argparse
import json

from manufacturing.records import formatted

from . import stage
from .stage import digest, require

HERE = stage.HERE
LOCK = HERE / "repair.json"
BASE = "9eb895d80e9e0e808762cff6aec2246ddbbcfdf670c82f9aebd3e19ab52f6516"
PARAMETERS = {
    "seven": ("MAX_FANOUT_CONSTRAINT", 7),
    "space": ("PL_TARGET_DENSITY_PCT", 64),
}
TRIALS = {
    "carry" + flip + key: ("carry" + flip + "square", name, value)
    for key, (name, value) in PARAMETERS.items()
    for flip in ("", "flip")
}


def files(mode):
    base, name, value = TRIALS[mode]
    project = stage.files(base)
    settings = json.loads(project["src/config.json"])
    if name == "MAX_FANOUT_CONSTRAINT":
        require(name not in settings, "added existing field")
    else:
        require(settings[name] == 72, "different density reference")
    settings[name] = value
    return {**project, "src/config.json": json.dumps(settings, indent=2) + "\n"}


def snapshot():
    require(
        digest(stage.manifest()) == digest(stage.LOCK.read_bytes()) == BASE,
        "wrong reference",
    )
    original = json.loads(stage.LOCK.read_bytes())["layouts"]
    layouts = {}
    for mode, (base, name, value) in TRIALS.items():
        record = {p: digest(v.encode()) for p, v in files(mode).items()}
        require(
            record.keys() == original[base]["files"].keys()
            and [k for k, v in record.items() if original[base]["files"][k] != v]
            == ["src/config.json"],
            "changed inputs",
        )
        layouts[mode] = {
            "reference": base,
            "parameter": name,
            "value": value,
            "files": record,
        }
    return formatted(
        {
            "schema": "sv-carryline-repair-1",
            "approved": False,
            "physical": False,
            "predecessor": BASE,
            "plan": digest((HERE / "repair.md").read_bytes()),
            "layouts": layouts,
        }
    )


def write(mode, root):
    require(snapshot() == LOCK.read_bytes(), "unregistered variation")
    root.mkdir(parents=True, exist_ok=False)
    for k, v in files(mode).items():
        out = root / k
        out.parent.mkdir(exist_ok=True, parents=True)
        with out.open("xb") as stream:
            stream.write(v.encode())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--register", action="store_true", help=argparse.SUPPRESS)
    group.add_argument("--stage", choices=TRIALS)
    opt = cli.parse_args()
    data = snapshot()
    if opt.register:
        with LOCK.open("xb") as stream:
            stream.write(data)
    require(LOCK.read_bytes() == data, "changed repair experiment")
    if opt.stage:
        write(opt.stage, stage.ROOT / "build/carryline" / opt.stage)
    print("Verified conditional repair configurations", digest(data))
