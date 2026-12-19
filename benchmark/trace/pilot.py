"""Development fixtures on widths already represented in the upstream training set."""

import argparse
import subprocess

from manufacturing.records import digest, require

from . import blocks, eda, inspect_run, model


def main(kind):
    report = model.locked()
    require(report["license"] == "MIT", "provenance")
    if kind == "fpga":
        require(
            digest((model.ROOT / "receipt.json").read_bytes())
            == digest(model.formatted(model.audit())),
            "selection drift",
        )
    else:
        eda.sv4.pdk(False)
        lef = eda.sv4.PDK / "lef/sg13cmos5l_stdcell.lef"
        require(
            inspect_run.area_table(lef.read_text()) == inspect_run.areas(),
            "cell dimensions",
        )
    failed = 0
    for task in blocks.PILOT:
        row = blocks.identity(*task)
        for side in [None] if kind == "fpga" else ("left", "right"):
            try:
                eda.execute(row, kind, side)
            except (
                OSError,
                ValueError,
                RuntimeError,
                subprocess.SubprocessError,
            ) as exc:
                print(
                    "Failed development fixture",
                    task,
                    kind,
                    side,
                    str(exc)[-950:],
                    flush=True,
                )
                failed += 1
    require(not failed, f"{failed} failed fixtures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=["fpga", "asic"])
    main(parser.parse_args().target)
