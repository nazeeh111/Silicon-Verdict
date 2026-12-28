"""Verify the installed IHP library snapshot, optionally from an existing cache."""

import argparse
from pathlib import Path

from characterization.library import CMOS, FIVE
from manufacturing.records import digest, require

from ..bypass.design import write
from ..bypass.pin_logic import libraries
from ..bypass.simulate import CELLS


def prepare(kit):
    libraries(kit)
    for name in CELLS:
        destination = CMOS / "verilog" / name
        expected = FIVE["files"]["verilog/" + name]
        if kit is not None and not destination.exists():
            hit = next(
                (
                    p
                    for p in kit.rglob(name)
                    if p.is_file() and digest(p.read_bytes()) == expected
                ),
                None,
            )
            require(hit is not None, "missing exact PDK simulation model " + name)
            write(destination.parent, {name: hit.read_bytes()})
        require(digest(destination.read_bytes()) == expected, "model identity")
    print("Verified pinned cell functions and both simulation models", FIVE["commit"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--libraries", type=Path, help="existing SG13CMOS5L installation"
    )
    prepare(parser.parse_args().libraries)
