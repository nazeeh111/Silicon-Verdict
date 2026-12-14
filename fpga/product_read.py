"""Collect checked functional packets. A submitted log alone proves no hardware origin."""

import argparse
import json
import re
from pathlib import Path

import demo
import product
import snapshot_audit

from asic.recurrence import archives
from manufacturing.records import digest, require

ROOT = Path(__file__).resolve().parent / "product-evidence"
PINS = {
    "linux-x64": "4d818d14556befac9502c97492c0033e3525137becb072fd21f0dc1bb08d024d",
    "darwin-arm64": "5178fcfc29fefd5f8539489dfe70e79ce57b3f71d716aae0f103ff0d84fc5df3",
}
RECEIPT = "cbe9ea833708edc4a2f4251be66cdbdac2076938846952b2075f61bf126724a4"
CLASS = "declared_product_fpga_serial"


def advance(value, mask):
    lo, hi = value & 255, value >> 8
    return sum(lo << bit for bit in range(8) if hi & (1 << bit)) ^ mask


def validate(i, mode, payload, tx, rx):
    require(
        len(tx) == 8
        and len(rx) == 24
        and tx[:7] == bytes([212, i, mode, *payload])
        and rx[:7] == bytes([93, *tx[1:7]])
        and snapshot_audit.crc(rx)
        and snapshot_audit.crc(tx),
        "frame type, size, echo or checksum",
    )
    require(96 <= mode <= 99 or 112 <= mode <= 126, "mode")
    offset = mode - 112
    n = mode - 96 if offset < 0 else 2
    a, b, c, d = payload
    original = bytearray([a, b] * 6 + [c, d, 0])
    if offset >= 0:
        original[offset] = 90
    require(rx[19:21] == original[12:14], "mask")
    m = int.from_bytes(original[12:14], "little")
    for j in range(6):
        v = int.from_bytes(original[2 * j : 2 * j + 2], "little")
        for _ in range(n):
            v = advance(v, m)
        require(
            rx[7 + 2 * j : 9 + 2 * j] == v.to_bytes(2, "little"),
            f"incorrect word {j} in packet {i}",
        )
    ref = original[14]
    if n:
        ref = ((ref & 240) ^ (240 if n % 2 else 0)) | 15
    require(
        rx[21] == ref and rx[22] == (160, 161, 163, 167)[n],
        "reference, scan or pulse count",
    )


def source(host):
    folder = ROOT / host
    require(
        host in PINS and digest((folder / "summary.json").read_bytes()) == PINS[host],
        "unbound build",
    )
    meta = product.verify(folder)
    raw = (folder / "frames.jsonl").read_bytes()
    for i, ((mode, v), line) in enumerate(
        zip(product.corpus(), raw.splitlines(), strict=True)
    ):
        row = json.loads(line)
        validate(
            i,
            mode,
            v,
            bytes.fromhex(row["request_hex"]),
            bytes.fromhex(row["reply_hex"]),
        )
    return meta["files"][product.IMAGE], raw


def report(raw=False, fetch=False):
    if RECEIPT:
        body = (ROOT / "product-board.json").read_bytes()
        require(digest(body) == RECEIPT, "board receipt")
        r = json.loads(body)
        prefix = "audit/fpga-product/"
        require(
            archives.check(r, "product-board")["files"]
            == {
                prefix + k: digest((ROOT / "linux-x64" / k).read_bytes())
                for k in (*product.FILES, "summary.json")
            },
            "different published bitstream or log",
        )
        if raw or fetch:
            archives.raw(r, "product-board", fetch)
    results = [source(host) for host in PINS]
    require(results and len({row[1] for row in results}) == 1, "cross-host replies")
    return results


def parse(line):
    def unique(items):
        d = dict(items)
        require(len(d) == len(items), "duplicate JSON property")
        return d

    return json.loads(line, object_pairs_hook=unique)


def replay(path, host):
    h, _ = source(host)
    raw = path.read_text().splitlines()
    require(len(raw) == len(product.corpus()), "one complete log required")
    devices = set()
    for i, ((mode, v), line) in enumerate(zip(product.corpus(), raw, strict=True)):
        row = parse(line)
        require(
            set(row)
            == {"evidence", "image_sha256", "device_id", "request_hex", "reply_hex"}
            and all(type(x) is str for x in row.values())
            and row["evidence"] == CLASS
            and row["image_sha256"] == h
            and re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", row["device_id"])
            and re.fullmatch("[a-f0-9]{16}", row["request_hex"])
            and re.fullmatch("[a-f0-9]{48}", row["reply_hex"]),
            "unexpected evidence or format",
        )
        devices.add(row["device_id"])
        validate(
            i,
            mode,
            v,
            bytes.fromhex(row["request_hex"]),
            bytes.fromhex(row["reply_hex"]),
        )
    require(len(devices) == 1, "mixed devices")
    return {
        "verified_replies": len(raw),
        "authenticated": False,
        "physical_timing": False,
        "origin": "operator declaration",
    }


def collect(port, path, host, device):
    require(re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", device), "device pseudonym")
    h, _ = source(host)
    with path.open("x") as out, demo.uart(port) as fd:
        for i, (mode, value) in enumerate(product.corpus()):
            tx = demo.framed(bytes([212, i, mode, *value]))
            rx = demo.transact(fd, tx)
            out.write(
                json.dumps(
                    {
                        "evidence": CLASS,
                        "image_sha256": h,
                        "device_id": device,
                        "request_hex": tx.hex(),
                        "reply_hex": rx.hex(),
                    },
                    sort_keys=True,
                )
                + "\n"
            )
            out.flush()
            validate(i, mode, value, tx, rx)
    return replay(path, host)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--host", choices=PINS)
    cli.add_argument("--device")
    cli.add_argument("--output", type=Path)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--port")
    mode.add_argument("--replay", type=Path)
    a = cli.parse_args()
    if a.port:
        require(
            a.host and a.output and a.device,
            "host, pseudonym and new output file required",
        )
        print(collect(a.port, a.output, a.host, a.device))
    elif a.replay:
        require(a.host, "host required")
        print(replay(a.replay, a.host))
    else:
        report(a.raw, a.fetch)
