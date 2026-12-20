"""Authenticate all serial transcripts from the two frozen UP5K images."""

import argparse
import gzip
import json

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import check, signed

PINS = {
    "carryspan": [
        "50609219688",
        "ee1e496007250149efbbe055c1afa2a764b6e1f7",
        "407ea95ba4e03cf57ecdf1d858502cd308bca017ed84ef9adff84c324bac8a67",
        32530,
        "830f0ba7f9904a2e2732a099bab9794d826d5c42587138f59a1ba0015e99aab9",
    ],
    "carryflipspan": [
        "50609238102",
        "e46f55bc30dfdca4dd77f9b2b7a30fc0993bb6ae",
        "052685b0679ad867d4fbc6d002c48baf76a33777bf99488871b775fccaf6263a",
        25162,
        "4cc71aaf3fb6bb24eceaa30149ab52cfa96a2cb0281e0566592117581af589f0",
    ],
}
SOURCE = "f258209854d0a9efe06f3cd65ca3c5e47e762b87"
STAGE = "feedback-carry-pins"


def audit(mode, body):
    wanted = signed.vectors(mode)
    report = json.loads(body)
    canonical = signed.expected(mode, wanted, report["replies"])
    require(
        canonical == report and body == formatted(report),
        "record or evidence class changed",
    )
    return len(wanted)


def read(mode, record=False, raw=False, fetch=False):
    run, sha, manifest, size, h = PINS[mode]
    name = mode + "-uart.json"
    base = check.ROOT / mode
    key = "audit/carryline-reports/" + name
    receipt = base / "scheduled-receipt.json"
    dest = base / "scheduled-uart.json.gz"
    if record:
        pin, files = archives.seal(run, sha, STAGE)
    else:
        pin = json.loads(receipt.read_bytes())
        if raw or fetch:
            files = archives.raw(pin, STAGE, fetch)
    m = archives.check(pin, STAGE)
    require(
        pin["pin"] == {"run": run, "commit": sha, "manifest_sha256": manifest}
        and m["head_sha"] == SOURCE
        and m["files"] == {key: h},
        "run or image input changed",
    )
    content = files[key] if record else gzip.decompress(dest.read_bytes())
    require(
        len(content) == size and digest(content) == h, "unrecognized serial transcript"
    )
    if raw or fetch:
        require(content == files[key], "different publication")
    n = audit(mode, content)
    if record:
        if not dest.exists():
            with dest.open("xb") as stream:
                stream.write(gzip.compress(content, compresslevel=6, mtime=0))
        if not receipt.exists():
            with receipt.open("xb") as stream:
                stream.write(formatted(pin))
        require(
            receipt.read_bytes() == formatted(pin)
            and gzip.decompress(dest.read_bytes()) == content,
            "would overwrite",
        )
    print(
        mode,
        n,
        "scheduled UART replies, one repeat after reset and five controls. FPGA simulation only.",
    )
    return n


def verify(**options):
    check.check(raw=options.get("raw", False), fetch=options.get("fetch", False))
    require(
        sum(read(m, **options) for m in PINS) == 290,
        "incomplete scheduled image replay",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    verify(**vars(cli.parse_args()))
