"""Replay a saved wire-map decision against exact coefficients and DEF identities."""

import argparse
import hashlib
import json
import re
import sys
from fractions import Fraction as F
from pathlib import Path

from .. import audit, routes
from ..audit import must
from . import cli, replay
from .availability import recover


def reference():
    """Verify every archived comparison once for a batch of saved decisions."""
    studies = replay.replay()
    defs = {layout: routes.design(layout)[1] for layout in audit.LAYOUTS}
    csv = hashlib.sha256(replay.table(studies)).hexdigest()
    return studies, defs, csv


def expected(data, case, mode, missing, error):
    """Reconstruct the best deterministic response to this exact missing wire."""
    must(type(case) is str and case in cli.CASES, "unknown model")
    must(
        type(mode) is str and mode in ("small", "extra", "loss", "reserve"),
        "unknown view",
    )
    must(
        type(error) is str
        and re.fullmatch(r"(0|[1-9][0-9]{0,2})(\.[0-9]{0,11}[1-9])?", error),
        "use an exact nonnegative error on the display grid",
    )
    value = F(error)
    studies, defs, digest = data
    code = cli.CASES[case]
    low, high = studies[code]
    group = (low if mode == "small" else high).winners[0]
    if mode == "reserve":
        plan = recover(low.tested)
        must(plan is not None, "standby plan unavailable")
        group = plan.pool
    lost = mode in ("loss", "reserve")
    if lost:
        must(type(missing) is str and missing in group, "lost wire outside pool")
    else:
        must(missing is None, "outage without an outage view")

    def outcome(wire):
        pool = set(group) - {wire}
        eligible = [keys for keys in low.tested if pool.issuperset(keys)]
        best = min(eligible, key=lambda keys: (-low.tested[keys], keys), default=())
        return best, low.tested.get(best, F(0))

    losses = []
    if lost:
        selected, radius = outcome(missing)
        for wire in group:
            keys, threshold = outcome(wire)
            losses.append(
                {
                    "missing": wire,
                    "strict_sign": value < threshold,
                    "reference_set": list(keys),
                }
            )
    else:
        selected, radius = group, (low if mode == "small" else high).best
    return {
        "schema": "sv-wire-view-v1",
        "decision": "HOLD",
        "physical": False,
        "measurements": 0,
        "evidence": "isolated_capacitor_model",
        "case": case,
        "contrast": code,
        "def_sha256": defs[code.split("/")[0]],
        "csv_sha256": digest,
        "view": mode,
        "error_ff": error,
        "pool": list(group),
        "missing": missing,
        "reference_set": list(selected),
        "strict_sign": value < radius,
        "limit_ff": [replay.fixed(radius), replay.fixed(radius, True)],
        "single_losses": losses,
    }


def verify(data, raw):
    request = json.loads(raw, object_pairs_hook=audit.distinct)
    must(type(request) is dict, "expected one saved decision")
    clean = expected(
        data, *(request.get(field) for field in ("case", "view", "missing", "error_ff"))
    )
    # Comparing canonical JSON also rejects booleans where integers are expected.
    must(
        json.dumps(request, sort_keys=True) == json.dumps(clean, sort_keys=True),
        "different wire decision",
    )
    return clean


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    paths = parser.add_mutually_exclusive_group(required=True)
    paths.add_argument("--file", type=Path, help="JSON from Save result")
    paths.add_argument(
        "--lines",
        action="store_true",
        help="read one JSON decision per line from stdin",
    )
    args = parser.parse_args()
    data = reference()
    if args.file:
        row = verify(data, args.file.read_bytes())
        print(
            "Verified",
            row["case"],
            row["view"],
            row["error_ff"],
            "fF.",
            "Strict sign." if row["strict_sign"] else "Zero possible.",
            "Model only. HOLD.",
        )
    else:
        count = 0
        for raw in sys.stdin.buffer:
            verify(data, raw)
            count += 1
        must(count > 0, "no decisions supplied")
        print(
            "Verified",
            count,
            "browser-format decisions against rational bounds and original DEF identities.",
        )


if __name__ == "__main__":
    main()
