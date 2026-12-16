"""Export only the verified one-tile timing models, with integer quarter-fs cells."""

import argparse
import json
from hashlib import sha256

from . import check, study

WEB = study.HERE.parents[1] / "docs/assignment"
TARGET = WEB / "data.js"


def body():
    packet, rows = check.read()
    if study.calculate() != packet:
        raise ValueError("different implementation costs")
    tables = {"full": packet["full"], **packet["per_corner"]}
    plans = {}
    for name, group in tables.items():
        check.verify(
            {k: v for k, v in rows.items() if name == "full" or k.endswith("/" + name)},
            group,
        )
        plans[name] = {}
        for mode in ("cell", "shared"):
            elements = {}
            for rival, test in group["challenges"].items():
                view = test if mode == "cell" else test["shared"]
                radius = view["radius_quarter_fs"]
                shifts = {}
                for scenario, row in group["costs_fs"].items():
                    directions = []
                    for m in check.METHODS:
                        offset = (
                            view["table_quarter_fs"][scenario][m] - 4 * row[m]
                            if mode == "cell"
                            else view["bias_quarter_fs"][m]
                        )
                        if abs(offset) != radius:
                            raise ValueError("non-extreme offset")
                        directions.append(offset // radius)
                    shifts[scenario] = directions
                elements[rival] = {"threshold": radius, "shifts": shifts}
            plans[name][mode] = elements
    data = {
        "evidence": check.PIN,
        "physical": False,
        "decision": "HOLD",
        "unit": "quarter_fs",
        "names": list(check.METHODS),
        "plans": plans,
        "costs": {s: [4 * row[m] for m in check.METHODS] for s, row in rows.items()},
    }
    return (
        "window.SV_ASSIGNMENT="
        + json.dumps(data, separators=(",", ":"), sort_keys=True)
        + ";\n"
    ).encode()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    buf = body()
    if args.write:
        TARGET.write_bytes(buf)
    if TARGET.read_bytes() != buf:
        raise ValueError("stale assignment panel")
    print(sha256(buf).hexdigest(), "24 comparisons, simulated timing only. HOLD")
