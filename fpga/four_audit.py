"""Verify the two UART demonstrations and their decoded netlist records."""

import argparse
import json

import four_serial as client
import fourway as build

from asic.recurrence import archives
from manufacturing.records import digest, require

JOB = "fourway-board"
PINS = {
    "four": "6a885d0b60d18b2db536efd597711976aaa9ab3b6e82838fb00bba1ebd319944",
    "exchange4": "e786f1ad6f1edbc6dc44fbda796341526cc3370f093eaf55a026657f29579bd2",
}
SOURCE = "573684cf5eaa79ce3c320bb2e61f9dd194d31806"


def check(mode, raw=False, fetch=False):
    folder = client.EVIDENCE / "linux-x64" / mode
    body = (folder / (JOB + ".json")).read_bytes()
    require(digest(body) == PINS[mode], "unrecognized build")
    receipt = json.loads(body)
    meta = archives.check(receipt, JOB)
    if raw or fetch:
        archives.raw(receipt, JOB, fetch)
    require(
        meta["head_sha"] == SOURCE
        and meta["files"]
        == {
            f"audit/fpga-fourway/{mode}/" + f: digest((folder / f).read_bytes())
            for f in build.FILES
        },
        "incomplete archive",
    )
    result = build.validate(mode, folder)
    require(
        result["files"][build.IMAGE] == client.image(mode, "linux-x64")
        and client.demo(mode, "linux-x64")["validated_replies"] == result["count"],
        "inconsistent controller",
    )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--raw", action="store_true")
    args = p.parse_args()
    for mode in PINS:
        check(mode, args.raw, args.fetch)
