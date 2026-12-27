"""Version E of the one-tile experiment. No board or shuttle operations."""

import json
from pathlib import Path

from manufacturing.records import digest, require

from .. import stage

HERE = Path(__file__).resolve().parent
PLAN = "5926aac8de20be45d7ea3e2c72dd728e779ae2b0c6e5285b5fff9f5343bca362"
FREEZE = "a634d0c73821696c139d335c5834aff2f6689edc"
VARIANTS = ("published", "tagged", "matched")
MODES = stage.MODES


def rtl(mode, variant):
    require(mode in MODES and variant in VARIANTS, "layout or control variant")
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "bypass plan changed")
    original = stage.rtl(mode)
    require(
        digest(stage.LOCK.read_bytes())
        == "6d29ff49b733f81671dfd61ed1915f4d628aa9e2ff3dd337f5a53ac8ebae93ca",
        "parent design",
    )
    recorded = json.loads(stage.LOCK.read_bytes())["inputs"][mode]["files"]
    require(digest(original.encode()) == recorded["src/project.v"], "source identity")
    if variant == "published":
        return original
    # The tag distinguishes both E-series models from existing devices.
    # The tagged reference has no programmable inversion.
    source = stage.replace(original, "{4'hd,invalid,done", "{4'he,invalid,done")
    if variant == "matched":
        for lane in range(2):
            source = stage.replace(
                source,
                "setting[7] ? {32{delayed_copy}} : y" + str(lane) + ";",
                "setting[7] ? {32{delayed_copy ^ setting["
                + str(4 + lane)
                + "]}} : y"
                + str(lane)
                + ";",
            )
    return source


def write(folder, data):
    """Create an isolated source tree with an existing-data check on resume."""
    require(folder.absolute() == folder.resolve(), "linked output path")
    folder.mkdir(parents=True, exist_ok=True)
    for name, raw in data.items():
        target = folder / name
        require(target.absolute() == target.resolve(), "linked output file")
        if not target.exists():
            with target.open("xb") as f:
                f.write(raw)
        require(target.read_bytes() == raw, "existing file differs: " + name)
