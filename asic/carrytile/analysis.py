"""Collect timing from original single-tile archives under all six operating views."""

import argparse
from pathlib import Path

from asic.carryspan import timing
from asic.carryspan.logic import simulate
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import delivery, stage

PAIRS = {m: (m, n) for m, n in zip(stage.MODES[::2], stage.MODES[1::2], strict=True)}


def run(sta, fetch, pair):
    verify(fetch)
    timing.REPORTS.mkdir(parents=True, exist_ok=False)
    for mode in PAIRS[pair]:
        bundle = delivery.read(mode, fetch)
        doc, net, *_ = bundle
        folder = stage.ROOT / "build/tile-routed" / mode
        stage.write(mode, folder)
        with (folder / "routed.v").open("xb") as fp:
            fp.write(net)
        test = simulate(folder, "routed.v", "routed", signature=stage.SIGNATURE)
        require(
            test["source"] == doc["relation"]["net"] == doc["net_sha256"], "tested net"
        )
        packet = {
            "schema": "sv-tile-routed-1",
            "physical": False,
            "approved": False,
            "mode": mode,
            "report": digest(formatted(doc)),
            "test": test,
        }
        with (timing.REPORTS / (mode + "-routed.json")).open("xb") as fp:
            fp.write(formatted(packet))
        print("Same routed model", mode, test["result"], flush=True)
        for corner in CORNERS:
            timing.record(mode, bundle, corner, sta)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--sta", type=Path, required=True)
    cli.add_argument("pair", choices=tuple(PAIRS))
    args = cli.parse_args()
    run(args.sta.resolve(), args.fetch, args.pair)
