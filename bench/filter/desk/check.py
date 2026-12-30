"""Verify an exported timing packet with only the Python standard library."""

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "guard")]
import inspect_scale
import read_schedule


def check():
    def load(name):
        path = HERE / name
        read_schedule.require(
            path.is_file()
            and not path.is_symlink()
            and path.stat().st_size <= 4_000_000
        )
        return json.loads(path.read_bytes(), object_pairs_hook=read_schedule.unique)

    path = HERE / "menu.csv"
    read_schedule.require(
        path.is_file() and not path.is_symlink() and path.stat().st_size <= 3_000_000
    )
    raw = path.read_text(encoding="utf8")
    settings = load("settings.json")
    read_schedule.require(
        set(settings) == {"limit_ppm", "local_ppm", "common_ppm", "separate", "fixed"}
    )
    limit = settings["limit_ppm"]
    nominal = load("nominal.json")
    decision = load("decision.json")
    read_schedule.check(raw, limit, nominal)
    selected = inspect_scale.verify(
        raw,
        decision,
        limit,
        settings["local_ppm"],
        settings["common_ppm"],
        settings["separate"],
        settings["fixed"],
    )
    print("VERIFIED. Both records agree with menu.csv and settings.json.")
    if selected is None:
        print("ABSTAIN under the requested error assumptions.")
    else:
        items = decision["candidates"][selected]
        print("Choose", selected, "under the requested error assumptions.")
        print(
            "Least evidence cost", items["effort"], "using", items["jobs"], "reports."
        )
    print("Review source data and assumptions separately. No hardware action.")


if __name__ == "__main__":
    try:
        check()
    except (
        TypeError,
        KeyError,
        IndexError,
        UnicodeError,
        ArithmeticError,
        RecursionError,
        ValueError,
        csv.Error,
        OSError,
    ):
        sys.exit("REJECTED. Restore the original inputs or export a new packet.")
