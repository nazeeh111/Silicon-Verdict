"""Reproduce the sizing screen and every pairwise logic proof without placement."""

import argparse
import subprocess
from decimal import Decimal
from pathlib import Path

from asic.carryjoint import logic as shared
from asic.carryspan import stage as span
from asic.offset.logic import MAP
from asic.offset.proof import LIB
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from . import proof, stage

EXPECTED = {
    "01": "19341.352800",
    "23": "19664.278200",
    "012": "24531.066000",
    "0123": "29560.885200",
}
LOCK = "6d29ff49b733f81671dfd61ed1915f4d628aa9e2ff3dd337f5a53ac8ebae93ca"
AREA = Decimal("202.08") * Decimal("154.98")


def screen(root, folder):
    rows = {}
    for label, local in EXPECTED.items():
        order = tuple(map(int, label))
        rtl = span.render(order)
        if label == "01":
            require(rtl == stage.rtl("carrytile"), "screen differs from implementation")
        dest = root / ("size-" + label)
        (dest / "src").mkdir(parents=True, exist_ok=False)
        (dest / "src/project.v").write_text(rtl)
        area = Decimal(shared.map_file(dest))
        require(area.is_finite() and area > 0, "invalid cell area")
        rows[label] = {
            "area_um2": str(area),
            "local_um2": local,
            "same_area": area == Decimal(local),
            "gross_fraction": str((area / AREA).quantize(Decimal("0.00001"))),
            "source": digest(rtl.encode()),
            "methods": [stage.PROGRAMS[i] for i in order],
        }
        print("size", label, rows[label])
    obj = {
        "schema": "sv-tile-screen-1",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "manifest": LOCK,
        "liberty": digest(LIB.read_bytes()),
        "program": digest(MAP.encode()),
        "gross_tile_um2": str(AREA),
        "yosys": subprocess.check_output(["yosys", "-V"], text=True).strip(),
        "rows": rows,
    }
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "tile-screen.json").open("xb") as handle:
        handle.write(formatted(obj))


def run(mode, base, out, *, routed=None):
    shared.run(
        mode,
        base / mode,
        out,
        routed,
        project=stage,
        prover=proof.prove,
        schema="sv-tile-logic-1",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--base", type=Path, default=stage.ROOT / "build/tile-logic")
    cli.add_argument("--out", type=Path, default=shared.REPORTS)
    cli.add_argument("--fetch", action="store_true")
    one = cli.add_mutually_exclusive_group()
    one.add_argument("--mode", choices=stage.MODES)
    one.add_argument("--screen-only", action="store_true")
    args = cli.parse_args()
    verify(args.fetch)
    require(
        stage.manifest() == stage.LOCK.read_bytes()
        and digest(stage.LOCK.read_bytes()) == LOCK,
        "registration",
    )
    if not args.mode:
        screen(args.base, args.out)
    if not args.screen_only:
        for which in [args.mode] if args.mode else stage.MODES:
            try:
                run(which, args.base, args.out)
            except Exception as exc:
                print(
                    "::error title=One-tile verification::",
                    which,
                    " ".join(str(exc).split())[-320:],
                    flush=True,
                )
                raise
