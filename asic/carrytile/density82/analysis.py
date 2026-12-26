"""Check the observed placement target and reuse the unmodified 78% analysis."""

import argparse
from pathlib import Path

from manufacturing.records import require

from ..density78 import analysis, placement
from . import delivery, stage

JOBS = {"carrybase": 160613209814, "carryflipbase": 160613359146}


def requests():
    results = placement.verify(pairs={82: (JOBS, delivery)}, home=stage.HERE)
    for r in results.values():
        require(
            r["initial"] == "0.8200" and r["minimum"] == "0.8000" and not r["warning"],
            "inactive target",
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sta", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    requests()
    if args.sta:
        analysis.run(args.sta.resolve(), args.fetch, pair=delivery)
