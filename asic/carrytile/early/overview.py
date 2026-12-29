"""Summarize layout geometry and reported macro checks without a device claim."""

import argparse
import json
from decimal import Decimal
from pathlib import Path

from manufacturing.records import digest, require

from ..bypass.design import write
from . import delivery as d
from . import forecast as f
from . import stage

NAME = "layout.md"
# Preserve the human labels used in the F study.
LABELS = {"carrytile": "Direct", "carryfliptile": "Neural"}


def report():
    rows = []
    counts = []
    raw_size = 0
    wire = {}
    warnings = set()
    for mode, run in d.RUNS.items():
        option, depth = stage.split(mode)
        loc = d.STORE / mode
        info = json.loads((loc / "delivery.json").read_bytes())
        require(
            info["run_data"]["run"] == run
            and info["commit"] == d.FREEZE
            and len(info["prechecks"]) == 10
            and info["decision"] == "HOLD"
            and info["physical"] is info["approved"] is False
            and info["files"][d.GDS] == info["gds_sha256"]
            and info["clock_ps"] == 125000
            and info["uncertainty_ps"] == 250
            and info["lvs"] == "unique macro match with black-box standard cells"
            and info["proof"]["next_bits"] == 142
            and info["proof"]["outputs"] == 24
            and info["proof"]["substitute_route_rejected"]
            and info["proof"]["substitute_logic_equal"]
            and info["registers"]["direct_bypass_stage"] == depth,
            "unsupported claim",
        )
        counts.append(len(info["files"]))
        packet = loc / "delivery.tar.xz"
        require(digest(packet.read_bytes()) == info["archive_sha256"], "archive")
        raw_size += packet.stat().st_size
        metrics = info["counts"]
        cells = metrics["design__instance__count__stdcell"]
        area = metrics["design__instance__area__stdcell"]
        wire[mode] = info["signal_route_um"]
        placements = info["placement"]
        first = Decimal(placements["initial"])
        last = (
            Decimal(placements["adjustments"][-1])
            if placements["adjustments"]
            else first
        )
        warnings.update(info["reported_warning_codes"])
        rows.append(
            f"| [{LABELS[option]}](records/{mode}/delivery.json) | {depth} | {cells:,} | {area:,.1f} | {wire[mode]:,} | {100 * first:.2f} → {100 * last:.2f}% | {info['setup_slack_ns']:.3f} | {info['hold_slack_ns']:.4f} | [{run}](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/{run}) |"
        )
    require(len(set(counts)) == 1, "inventory mismatch")
    delta = [wire[o + "-b108"] - wire[o + "-b112"] for o in f.ORDERS]
    return f"""# Four routed macros from one-pin interventions

[Frozen sources and forecasts](https://github.com/nazeeh111/Silicon-Verdict/tree/{d.FREEZE}/asic/carrytile/early) · [Netlists](maps/) · [First-build receipts](artifacts.json) · [Rebuild the package](export.py)

Both lane orders use the same arithmetic buffer at stage 112. The bypass changes from a direct connection at 112 to one at 108. The map changes exactly one gate input in each order. After routing the signal wire length changes by **{delta[0]:+,} µm for Direct first** and **{delta[1]:+,} µm for Neural first**. Those changes include a fresh implementation of the rest of the design.

| First adder | Bypass stage | Cells | Area (µm²) | Signal wire (µm) | Placement density | Setup (ns) | Hold (ns) | Public job |
|---|---:|---:|---:|---:|---:|---:|---:|---|
{chr(10).join(rows)}

Area and cell count are the final standard-cell metrics. Density is the initial and final reported placement target. Setup and hold are the worst macro slacks at a 125 ns clock. They include the reference instrumentation. Neither is the clearance predicted in the [study plan](plan.md).

## Evidence boundary

All four first jobs completed. Each isolated macro passed ten Tiny Tapeout prechecks. Netgen reported a unique comparison with black-box cells. The build receipts retain the warning codes {", ".join(sorted(warnings))}. The gate regressions ran 2,906 trials, 227,896 checks and 18 guards per layout. The independent logic check compares all 142 next-state bits and 24 output bits. A deliberate change by one delay stage passes a Boolean comparison and fails the connectivity test in every case.

The [clean Linux logic run](https://github.com/nazeeh111/Silicon-Verdict/actions/runs/52498054679) regenerated the four standalone maps. The first Yosys comment line names a different compiler path on the two hosts. [The Linux receipt](linux.json) retains the full-file digests. Removing that one line for comparison leaves identical Verilog bytes. The original files remain intact.

The {sum(counts)} selected files occupy {raw_size:,} bytes in four compressed archives. These include the original GDS, OASIS, LEF, routed netlist, powered netlist, SPICE, nominal SPEF, corner SDF, clock constraints, process identities, placement data, prechecks and test results. The archive reader checks the exact membership and all lengths before building a review folder.

## Reproduce one package

Run these commands from the project root. Choose a fresh output directory. The export includes the original Tiny Tapeout submission members, sources, tests, evidence and a checksum file.

```sh
python3 -B -m asic.carrytile.early.hosts
python3 -B -m asic.carrytile.early.delivery --full
python3 -B -m asic.carrytile.early.export carrytile-b108 --out build/review-b108
(cd build/review-b108 && shasum -a 256 -c SHA256SUMS)
python3 -B -m unittest -v asic.carrytile.early.test_export
```

**HOLD.** All four are alternative, unfilled one-tile layouts. The interface, status and top name are shared. An operator needs independent layout identification. These files provide no integrated carrier check, calibrated pulse transfer, device data, spending permission or fabrication approval.
""".encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    opt = cli.parse_args()
    raw = report()
    if opt.out:
        write(opt.out, {NAME: raw})
    require(((opt.out or stage.HERE) / NAME).read_bytes() == raw, "report")
    print("Compared four direct bypass receipts.")
