"""Blind pulse-pair reconstruction from a uniform sequence of voltage labels."""

import argparse
import json
from fractions import Fraction as Q
from itertools import groupby, pairwise
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import collect
from .calibration import BINS, HIGH, LOW, RATE, TIME


def pitch(rate):
    require(
        type(rate) is int and rate in RATE and 1000000 % rate == 0, "unregistered rate"
    )
    return 1000000 // rate


def encode(percent):
    """Use normalized percent. The label interval at 80 starts at exactly 80%."""
    require(isinstance(percent, Q), "rational percent required")
    return min(HIGH, max(LOW, percent // 1))


def read(bins, step, table):
    """Times in fs relative to the first sample. No knowledge of phase or target."""
    require(
        type(step) is int
        and step > 0
        and bins
        and all(type(v) is int and LOW <= v <= HIGH for v in bins),
        "bad samples",
    )

    def group(item):
        return "middle" if item[1] in BINS else item[1]

    parts = [(k, list(values)) for k, values in groupby(enumerate(bins), group)]
    require(
        [g[0] for g in parts]
        == [LOW, "middle", HIGH, "middle", LOW, "middle", HIGH, "middle", LOW],
        "unknown pulse segmentation",
    )
    bounds = []
    for kind, (_, samples) in zip(collect.DIRECTIONS, parts[1::2], strict=True):
        offsets = table[kind]
        lo = max(i * step - offsets[str(j)][1] for i, j in samples)
        hi = min(i * step - offsets[str(j)][0] for i, j in samples)
        require(lo <= hi, "incompatible offsets")
        bounds.append([lo, hi])
    require(all(a[1] < b[0] for a, b in pairwise(bounds)), "overlapping crossings")
    return {
        "crossings_fs": bounds,
        "period_fs": [
            bounds[2][0] - bounds[0][1] - TIME,
            bounds[2][1] - bounds[0][0] + TIME,
        ],
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("sample", type=Path, help="one saved voltage-label witness")
    a = cli.parse_args()
    data = json.loads(a.sample.read_bytes())
    require(
        set(data) == {"rate", "channel", "calibration_sha256", "bins"}, "sample schema"
    )
    raw = (collect.OUT / "calibration.json").read_bytes()
    require(digest(raw) == data["calibration_sha256"], "different calibration")
    table = json.loads(raw)["offsets_fs"][data["channel"]]
    decision = read(data["bins"], pitch(data["rate"]), table)
    print(
        formatted(
            {"physical": False, "approved": False, "simulation_only": True, **decision}
        ).decode(),
        end="",
    )


if __name__ == "__main__":
    main()
