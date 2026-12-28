"""Derive one isolated experimental F controller from a locked E parent."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, require

from ..bypass import design as parent
from ..bypass import project
from ..bypass.pair import replay

HERE = Path(__file__).resolve().parent
MODES = ("carrytile", "carryfliptile")
WIDTHS = (0, 8, 32)
WORD = (1 << 32) - 1
TABLE = parent.HERE / "records/directions/classes.csv"
TABLE_SHA = "828c137e56e43c62608edc5ca77bda1f520b146a828514e9632618b515fc7d07"


def rtl(mode, width):
    require(mode in MODES and type(width) is int and width in WIDTHS, "unknown build")
    lock = project.LOCK.read_bytes()
    require(digest(lock) == replay.LOCK, "parent registry")
    control = json.loads(lock)["inputs"][mode + "-matched"]
    source = parent.rtl(mode, "matched")
    require(digest(source.encode()) == control["files"]["src/project.v"], "E source")
    require(
        "setting[2]" not in source and "setting[3]" not in source, "occupied control"
    )
    require(source.count("{4'he,invalid,done") == 1, "E status")
    source = source.replace("{4'he,invalid,done", "{4'hf,invalid,done")
    if width:
        for lane in range(2):
            net = f"q{lane}"
            mark = f"    reg [31:0] {net};"
            old_port = f".b({net}),.cin(delayed_sum)"
            require(
                source.count(mark) == source.count(old_port) == 1, "register binding"
            )
            mask = f"32'h{(1 << width) - 1:08x}"
            line = (
                f"    wire [31:0] decoded{lane} = {net} ^ "
                f"({mask} & {{32{{~setting[{2 + lane}]}}}});"
            )
            source = source.replace(mark, mark + "\n" + line)
            source = source.replace(old_port, f".b(decoded{lane}),.cin(delayed_sum)")
    return source


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=MODES)
    cli.add_argument("width", type=int, choices=WIDTHS)
    args = cli.parse_args()
    print(rtl(args.mode, args.width), end="")
