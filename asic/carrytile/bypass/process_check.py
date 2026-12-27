"""Check the retained E-series deck reports and optionally reconstruct the copies."""

import argparse
import json

from characterization.library import verify
from manufacturing.records import digest, require

from ..density78 import process_check as common
from . import carrier, review

REGISTRY_SHA = "b3c99a95cb1d2793e0d398ec8a2fb36c58ff1ba98ee670ad87e7661552df5600"
REGISTRY = review.HOME / "process" / "pins.json"


def inputs():
    raw = REGISTRY.read_bytes()
    require(digest(raw) == REGISTRY_SHA, "different process registry")
    pins = json.loads(raw)
    require(
        set(pins) == set(carrier.PINS) and len({r["run"] for r in pins.values()}) == 4,
        "process run count",
    )
    return pins


def read(mode):
    receipt, doc, selection = common.load(carrier, mode, inputs()[mode], review.REV)
    common.validate(doc, selection, carrier, mode)
    return receipt, doc, selection


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--fetch",
        action="store_true",
        help="use a temporary Git store for the raw reports, kits and build manifests",
    )
    p.add_argument(
        "--raw", action="store_true", help="use already available raw reports"
    )
    p.add_argument(
        "--solve",
        action="store_true",
        help="also repeat the complete detached fill search",
    )
    args = p.parse_args()
    pins = inputs()
    if args.fetch:
        verify(True)
        sources = [v["commit"] for v in pins.values()]
        sources.extend(
            v[k] for v in carrier.PINS.values() for k in ("evidence", "kit_tree")
        )
        with review.detached(sources):
            common.check(carrier, pins, review.REV, raw=True, solve=args.solve)
    else:
        common.check(
            carrier, pins, review.REV, raw=args.raw or args.solve, solve=args.solve
        )
