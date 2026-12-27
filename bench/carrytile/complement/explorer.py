"""Build the compact offline data for the simultaneous-capture explorer."""

import argparse
import csv
import hashlib
import json
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RECORDS = Path(__file__).resolve().parent / "records"
DEST = ROOT / "docs/contrast/data.js"
ENDPOINTS = "fd88c1a941ac4e05805320cb18b5b28707937f7e096f36199dc77daf34dc3234"
SCHEDULE = "7d2eb549e11da6216a0a50a33f3158a8286deaaae57c9c7f0ff0e182ef765219"
LOGIC = "06477fe5e26ad8d4ca0e3aded4720445fda2ea8a2ebee5f49d4f34d9816d0076"
ORDER = ("original", "six", "eight", "universal")
LAYOUTS = (
    ("six", "carrytile", 0, 1),
    ("six", "carryfliptile", 1, 0),
    ("six", "carryrace", 1, 2),
    ("six", "carryfliprace", 2, 1),
    ("six", "carrybase", 0, 2),
    ("six", "carryflipbase", 2, 0),
    ("transfer", "carrybase", 0, 2),
    ("transfer", "carryflipbase", 2, 0),
)


def checked(data, stamp):
    if hashlib.sha256(data).hexdigest() != stamp:
        raise ValueError("archived source changed")
    return data


def make():
    schedule = json.loads(
        checked((RECORDS / "simultaneous.json").read_bytes(), SCHEDULE)
    )
    logic = json.loads(
        checked((RECORDS / "simultaneous_logic.json").read_bytes(), LOGIC)
    )
    data = checked(zlib.decompress((RECORDS / "maxima.csv.z").read_bytes()), ENDPOINTS)
    if any(
        doc["decision"] != "HOLD"
        or doc["physical"] is not False
        or doc["approved"] is not False
        for doc in (schedule, logic)
    ):
        raise ValueError("evidence boundary")
    table = {}
    for r in csv.DictReader(data.decode("ascii").splitlines()):
        key = (
            r["group"],
            r["mode"],
            r["corner"],
            int(r["initial_carry"]),
            int(r["family"]) * 33 + int(r["low_ones"]),
            int(r["lane"]),
        )
        if key in table:
            raise ValueError("repeated endpoint")
        bit = int(r["bits"]) if r["bits"] else None
        period = int(r["strict_max_fs"]) if r["strict_max_fs"] else None
        if (bit is None) != (period is None):
            raise ValueError("incomplete endpoint")
        table[key] = [bit, period]
    targets = []
    for group, mode, _, _ in LAYOUTS:
        for corner in ("ff", "tt", "ss"):
            for carry in (0, 1):
                for index in range(99):
                    for lane in (0, 1):
                        targets.append(
                            table.pop((group, mode, corner, carry, index, lane))
                        )
    if table or len(targets) != 9504:
        raise ValueError("endpoint census")
    menus = []
    for key in ORDER:
        info = schedule["coverage"][key]
        reports = logic["layouts"].values()
        menus.append(
            {
                "key": key,
                "words": schedule["representatives"][key],
                "cost": info["transactions_per_layout"],
                "both": sum(v["sum_copy"] for v in info["counts"].values()),
                "views": sum(row["injections"][key]["selected"] for row in reports),
                "distinct": sum(
                    row["injections"][key]["distinct_within_menu"] for row in reports
                ),
            }
        )
    doc = {
        "layouts": LAYOUTS,
        "menus": menus,
        "targets": targets,
        "physical": False,
        "decision": "HOLD",
    }
    return (
        "globalThis.verdictInputs = "
        + json.dumps(doc, separators=(",", ":"), sort_keys=True)
        + ";\n"
    ).encode("ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--emit", action="store_true", help="print regenerated JavaScript to stdout"
    )
    args = parser.parse_args()
    payload = make()
    if args.emit:
        print(payload.decode("ascii"), end="")
    elif payload != DEST.read_bytes():
        raise ValueError("explorer data changed")
    else:
        print(
            "9,504 endpoint records and four schedules",
            hashlib.sha256(payload).hexdigest(),
        )
