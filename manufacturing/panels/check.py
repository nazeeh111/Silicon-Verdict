"""Independently check the upper bound, union and reversible GDS insertion."""

import argparse
import json

from manufacturing.density import place, stream, strips
from manufacturing.devices.sources import GDS
from manufacturing.records import digest, formatted, require

from . import bounds, diagnostic


def validate(mode):
    bound = json.loads(bounds.table(mode).read_bytes())[mode]
    w, h = bounds.size(mode)
    require(
        (bound["width_nm"], bound["height_nm"]) == (w, h)
        and mode == bound["mode"]
        and bounds.compute.scope("panel_" + mode) == bound["gds"]
        and bound["physical"] is bound["approved"] is False,
        "scope",
    )
    for policy, r in bound["bounds"].items():
        require(
            policy in ("manual", "strict")
            and 0 < r["origins"]
            and r["drawn_nm2"] + min(r["rows_nm2"], r["columns_nm2"]) == r["upper_nm2"]
            and r["drawn_nm2"]
            < r["upper_nm2"]
            <= r["drawn_nm2"] + r["envelope_nm2"]
            <= w * h
            and r["decision"]
            == (
                "insufficient" if 100 * r["upper_nm2"] < 35 * w * h else "inconclusive"
            ),
            "bound",
        )
    require(set(bound["bounds"]) == {"manual", "strict"}, "policy set")
    return bound


def readback(mode, fetch):
    bound = validate(mode)
    gds = place.source("panel_" + mode, fetch)[0][GDS]
    metal = sorted(stream.boxes(gds))
    parts = list(strips.strips(metal))
    require(
        len(metal) == bound["raw"]
        and digest(formatted(metal)) == bound["geometry"]
        and len(parts) == bound["pieces"]
        and digest(formatted(parts)) == bound["union"]
        and all(
            v["drawn_nm2"] == sum(map(place.square_area, parts))
            for v in bound["bounds"].values()
        ),
        "stream coverage",
    )
    # In-memory grammar test only. This insertion is deliberately not checked for spacing.
    trial = {k: [[0, 0, 1000, 1000]] for k in place.LEVELS}
    data, rec = place.insert(gds, trial)
    info = {"insert": rec}
    require(trial == diagnostic.recover(gds, data, info), "round trip")
    for pos in (5, rec["position"] + 6, len(data) - 1):
        changed = bytearray(data)
        changed[pos] ^= 1
        try:
            diagnostic.recover(gds, bytes(changed), info)
        except ValueError:
            continue
        raise ValueError("mutated stream accepted")
    print(mode, "verified", len(metal), "rectangles and rejected three altered streams")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--matched", action="store_true")
    cli.add_argument("--single", action="store_true")
    args = cli.parse_args()
    require(not (args.single and args.matched), "choose one study")
    for name in (
        bounds.SINGLE
        if args.single
        else bounds.MATCHED
        if args.matched
        else bounds.MODES
    ):
        if args.raw or args.fetch:
            readback(name, args.fetch)
        else:
            for k, r in validate(name)["bounds"].items():
                print(name, k, r["upper_nm2"], r["decision"])
