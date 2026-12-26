"""Repeat proofs, the complete scoreboard and timing queries on both 78% layouts."""

import argparse
from pathlib import Path

from asic.carryjoint import logic
from asic.carryspan import timing
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import formatted

from ..proof import prove
from . import delivery


def run(sta, fetch, *, pair=delivery):
    stage = pair.stage
    verify(fetch)
    out = timing.REPORTS
    out.mkdir(parents=True, exist_ok=False)
    for mode in stage.MODES:
        bundle, _ = pair.inspect(mode, fetch)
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
            stage.ROOT / f"build/density{stage.TARGET}-logic" / mode,
            out,
            routed=net,
            project=stage,
            prover=prove,
            schema=f"sv-{stage.TARGET}-logic-1",
        )
        for corner in CORNERS:
            timing.record(mode, bundle, corner, sta)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--sta", type=Path, required=True)
    args = p.parse_args()
    run(args.sta.resolve(), args.fetch)
