"""Recheck every transistor comparison and full-deck report on the original streams."""

import argparse

from asic.carryline import device_checks
from asic.carryline.devices import JOINT
from manufacturing.records import require

from . import stage

BATCHES = {
    "64": {
        "pins": {
            "carryjoint": ["50635831338", "b42e39ae0840e5e2d87e6a931be31b8e3afec75e"],
            "carryflipjoint": [
                "50635853521",
                "3d41b0e175067f5cd435ea4399b42f205f529251",
            ],
        },
        "revision": "2c8aa2904dda273a457920f6ff52ff4fb4506051",
    }
}


def audit(density, **options):
    row = BATCHES[density]
    modes = stage.MODES[:2] if density == "64" else stage.MODES[2:]
    require(set(row["pins"]) == set(modes) <= set(JOINT), "wrong device batch")
    device_checks.reports(
        row["pins"], row["revision"], "joint-" + density + ".json", **options
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("density", choices=BATCHES)
    parser.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    opts = vars(parser.parse_args())
    audit(opts.pop("density"), **opts)
