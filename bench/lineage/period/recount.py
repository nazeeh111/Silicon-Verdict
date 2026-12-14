"""Replay the Boolean population before timing in an offline evidence clone."""

import argparse
import json

from manufacturing import monitor
from manufacturing.records import digest, formatted, TOP, require
from . import backwards, model


def replay(fetch=False):
    require(digest((model.ROOT / "plan.md").read_bytes()) == model.PLAN, "wrong plan")
    for name, tasks in model.LAYOUTS.items():
        info, files = monitor.inspect(name, fetch)
        net = files["submission/" + TOP + ".v"]
        ref = model.ROOT / (name + "-logic.json")
        require(
            formatted(backwards.recount(net, tasks)) == ref.read_bytes(),
            "different Boolean population",
        )
        print(name, info["gds_sha256"], digest(net))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    replay(cli.parse_args().fetch)
