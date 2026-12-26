"""Repeat proofs, the complete scoreboard and timing queries on both 78% layouts."""

import argparse
from pathlib import Path

from asic.carryjoint import logic
from asic.carryspan import timing
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import formatted

from ..proof import prove
from . import delivery, stage


def run(sta, fetch):
    verify(fetch)
    out = timing.REPORTS
    out.mkdir(parents=True, exist_ok=False)
    for mode in stage.MODES:
        bundle, _ = delivery.inspect(mode, fetch)
        doc, net, *_ = bundle
        with (out / (mode + "-delivery.json")).open("xb") as f:
            f.write(formatted(doc))
        print(
            mode,
            doc["gds_sha256"],
            doc["cell_utilization"],
            doc["hold_slack_ns"],
            doc["gate_result"],
            flush=True,
        )
        logic.run(
            mode,
            stage.ROOT / "build/density78-logic" / mode,
            out,
            routed=net,
            project=stage,
            prover=prove,
            schema="sv-78-logic-1",
        )
        for corner in CORNERS:
            timing.record(mode, bundle, corner, sta)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--sta", type=Path, required=True)
    args = p.parse_args()
    run(args.sta.resolve(), args.fetch)
