"""Apply the existing detached fill and device test to the four E layouts."""

import argparse
from types import SimpleNamespace

from manufacturing.records import require

from . import project, routed

PINS = routed.selection()
LOCK = routed.LOCK
stage = SimpleNamespace(
    MODES=project.MODES,
    HERE=project.HERE,
    TARGET=project.TARGET,
    PLAN="2ca49e34d360442e28bbe7dbc42ee8cc27b670eef803bc924f7ccc36285bc595",
)


def inspect(mode, fetch):
    require(mode in PINS and routed.read_spec().PLAN == stage.PLAN, "E project")
    pin = PINS[mode]
    if fetch:
        routed.obtain({mode: pin})
    return routed.load_layout(mode, pin)


def pair():
    return SimpleNamespace(stage=stage, PINS=PINS, LOCK=LOCK, inspect=inspect)


if __name__ == "__main__":
    from ..density78.carrier import perform

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=stage.MODES)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    perform(args.mode, args.fetch, pair=pair())
