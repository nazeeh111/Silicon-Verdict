"""Run the registered held-path queries for both placements and all corners."""

import argparse
import subprocess
from pathlib import Path

from asic.carryspan import timing
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import require

from . import delivery


def run(sta, fetch, density):
    verify(fetch)
    timing.REPORTS.mkdir(parents=True, exist_ok=False)
    errors = []
    for mode in delivery.pair(density):
        bundle = delivery.read(mode, fetch)
        for corner in CORNERS:
            try:
                timing.record(mode, bundle, corner, sta)
            except (
                ValueError,
                KeyError,
                RuntimeError,
                IndexError,
                subprocess.SubprocessError,
            ) as exc:
                msg = " ".join(str(exc).split())[-440:]
                errors.append((mode, corner, msg))
                print(
                    f"::error title=Repeated layout {mode} {corner}::{msg}", flush=True
                )
    require(not errors, "incomplete view set " + str(errors))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--sta", type=Path, required=True)
    cli.add_argument("--density", choices=("64", "60"), default="64")
    args = cli.parse_args()
    run(args.sta.resolve(), args.fetch, args.density)
