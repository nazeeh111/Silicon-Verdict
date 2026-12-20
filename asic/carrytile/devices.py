"""Recheck the original hierarchical comparisons by independently archived layout pair."""

import argparse

from asic.carryline import device_checks, devices
from manufacturing.panels import bounds
from manufacturing.records import require

from .analysis import PAIRS

REVISION = "4b04c5704403c93f64350833b9ad0eeacfbece66"
PINS = {
    "carrybase": ["50667599158", "d4e82e3cb7fa312909bd936961b6ef71b79cfc80"],
    "carryflipbase": ["50667610924", "7cbe1e14da88788fd724ea78cddcdcdaf47cb400"],
    "carrytile": ["50667538449", "0f299109a4b3290153fc5779b1524784fe461798"],
    "carryfliptile": ["50667560676", "286583c8f25ffa7ee686f897ea818625ff87679e"],
    "carryrace": ["50667580066", "44fef852534776d4250935c318b59f6917f33407"],
    "carryfliprace": ["50667590480", "d9c19c1b95fb80a0349a3aad1ea52cf6c91f6803"],
}


def check(group, *, capture=False, raw=False, fetch=False):
    require(tuple(devices.TILES) == bounds.TILES, "one-tile device set")
    modes = PAIRS[group]
    require(all(m in PINS for m in modes), "unavailable device archive")
    pins = {m: PINS[m] for m in modes}
    device_checks.reports(
        pins, REVISION, "tile-" + group + ".json", capture=capture, raw=raw, fetch=fetch
    )
    for m in modes:
        base = devices.record(m)[0]
        require(
            base["tiles"] == "1x1" and not base["electrical_exception"],
            "invalid floorplan",
        )
        if capture or raw or fetch:
            body = bounds.check_repeated(m, fetch=fetch)
            require(body["gds"] == base["gds_sha256"], "different stream")
        else:
            bounds.drawing_plan(m)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pair", choices=tuple(PAIRS))
    flag = cli.add_mutually_exclusive_group()
    flag.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    flag.add_argument("--raw", action="store_true")
    flag.add_argument("--fetch", action="store_true")
    opts = vars(cli.parse_args())
    check(opts.pop("pair"), **opts)
