"""Validate the Linux replays of four charge networks and two Mac-packed images."""

import argparse
import json

from asic.recurrence import archives
from fpga.carryspan import hosts
from manufacturing.loading import networks
from manufacturing.records import digest, formatted, require

HERE = hosts.build.HERE / "mac"
STORE = networks.check_carry.STORE
SOURCE = "d81f52ed08704d127828fc0b659b16769d31f043"
PINS = {
    "networks": [
        "50631760417",
        "77d8edecf49970334db0ae56e7a29c4c4c3b56ee",
        "480b591e93ec4135f99e585bce54e8c283e05982dbf98d0470edd8adbdc1e922",
    ],
    "carryspan": [
        "50631764410",
        "202a5bb2d6e1ad3f07fcf60fb3b6b88e8fee10f4",
        "8a90554b34ff2c6bdcb228f048cf09077ee93d8ea3822dca4880982cdebaa319",
    ],
    "carryflipspan": [
        "50631769217",
        "5fa2513bd3ed680851989391ea57f33ee9b13d86",
        "ca7ba730e234a04a3feafd70afa929ca9501c05635e5c3214f446d9e1470a77d",
    ],
}
PREFIX = "audit/carryline-reports/"


def confirm(label, expected, *, bind=False, raw=False, fetch=False):
    group = label == "networks"
    job = "feedback-carry-nets" if group else "feedback-carry-hosts"
    receipt = (STORE if group else HERE / label) / "linux-replay.json"
    run, sha, manifest = PINS[label]
    if bind:
        proof, files = archives.seal(run, sha, job)
    else:
        proof = json.loads(receipt.read_bytes())
    require(
        proof["pin"] == {"commit": sha, "run": run, "manifest_sha256": manifest},
        "archive pin",
    )
    m = archives.check(proof, job)
    require(
        m["head_sha"] == SOURCE
        and digest(formatted(m)) == manifest
        and m["files"] == {PREFIX + k: digest(v) for k, v in expected.items()},
        "different replay",
    )
    if not bind and (raw or fetch):
        files = archives.raw(proof, job, fetch)
    if bind or raw or fetch:
        require(files == {PREFIX + k: v for k, v in expected.items()}, "changed files")
    if bind and not receipt.exists():
        with receipt.open("xb") as stream:
            stream.write(formatted(proof))
    require(receipt.read_bytes() == formatted(proof), "changed receipt")


def main(**options):
    tables = {}
    for mode in networks.PINS:
        document = networks.check(mode)
        tables[mode + "-verified.json"] = formatted(document)
        require(
            tables[mode + "-verified.json"]
            == (STORE / mode / "summary.json").read_bytes(),
            "charge result",
        )
    confirm("networks", tables, **options)
    print(
        "Verified",
        len(tables),
        "charge tables against the archived re-solve",
        flush=True,
    )
    count = 0
    for mode in hosts.IMAGES:
        hosts.inspect(mode)
        frame = hosts.bank(mode)
        evidence = formatted(hosts.report(mode, frame + [frame[-1]]))
        confirm(mode, {mode + "-mac.json": evidence}, **options)
        print(mode, len(frame) + 1, "decoded replies including one after reset")
        count += len(frame) + 1
    print(count, "decoded FPGA replies. Simulation only.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--raw",
        action="store_true",
        help="also compare all three original Git archives",
    )
    parser.add_argument(
        "--fetch", action="store_true", help="fetch and compare public archives"
    )
    main(**vars(parser.parse_args()))
