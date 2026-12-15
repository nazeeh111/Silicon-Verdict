"""Record or replay a named mixed FPGA image. With no port, inspect packets offline."""

import argparse
import json
import os
import re
import select
import time
from pathlib import Path

import demo
import paired_inputs as images

from firmware import mixed as wire
from manufacturing.records import digest, require

DECLARED = "operator_declared_fpga_uart"
HOSTS = (images.REMOTE, images.LOCAL)


def identity(mode, host):
    require(mode in wire.ASSIGNMENTS and host in HOSTS, "board variant")
    base = images.ROOT / host
    if host == images.REMOTE:
        receipt = (base / "paired-board.json").read_bytes()
        manifest = json.loads(receipt)["manifest"]
        require(digest(receipt) == images.LINUX, "Linux receipt")
        key = manifest["files"]["audit/fpga-mixed/" + mode + "/" + images.paired.IMAGE]
    else:
        receipt = (base / "inputs.json").read_bytes()
        require(digest(receipt) == images.LOCK, "macOS receipt")
        key = json.loads(receipt)[mode]["files"][images.paired.IMAGE]
    require(
        key == digest((base / mode / images.paired.IMAGE).read_bytes()), "image changed"
    )
    return key


def entry(mode, host, device, seq, key, tx, rx):
    require(re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", device), "pseudonym")
    return {
        "record": "sv-mixed-serial-1",
        "source": DECLARED,
        "layout": mode,
        "build": host,
        "image_sha256": key,
        "pseudonym": device,
        "sequence": seq,
        "request": tx.hex(),
        "response": rx.hex(),
    }


def unique(items):
    obj = dict(items)
    require(len(items) == len(obj), "duplicate field")
    return obj


def replay(path, mode, host):
    key = identity(mode, host)
    raw = path.read_bytes()
    lines = raw.splitlines()
    expected = wire.vectors()
    require(len(lines) == len(expected) == 42, "incomplete log")
    device = None
    for i, (line, tx) in enumerate(zip(lines, expected, strict=True)):
        r = json.loads(line, object_pairs_hook=unique)
        require(
            isinstance(r, dict)
            and type(r.get("sequence")) is int
            and all(type(r.get(k)) is str for k in ("pseudonym", "response"))
            and re.fullmatch(r"[a-f0-9]{56}", r["response"]),
            "invalid row",
        )
        if device is None:
            device = r["pseudonym"]
        rx = bytes.fromhex(r["response"])
        require(
            r == entry(mode, host, device, i, key, tx, rx),
            "wrong subject, order or stimulus",
        )
        wire.verify(mode, tx, rx)
    return {
        "image_sha256": key,
        "file_sha256": digest(raw),
        "verified_replies": len(lines),
        "source": DECLARED,
        "authenticated": False,
        "physical_timing": False,
    }


def transact(fd, packet, timeout=1.0):
    wire.decode(packet)
    if os.write(fd, packet) != len(packet):
        raise OSError("short UART write")
    deadline = time.monotonic() + timeout
    data = bytearray()
    while len(data) < 28:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            break
        part = os.read(fd, 28 - len(data))
        if not part:
            break
        data.extend(part)
    return bytes(data)


def capture(path, mode, host, device, port):
    key = identity(mode, host)
    require(re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", device), "invalid pseudonym")
    with path.open("x") as out, demo.uart(port) as fd:
        for i, tx in enumerate(wire.vectors()):
            rx = transact(fd, tx)
            out.write(
                json.dumps(entry(mode, host, device, i, key, tx, rx), sort_keys=True)
                + "\n"
            )
            out.flush()
            wire.verify(mode, tx, rx)
    return replay(path, mode, host)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("layout", choices=wire.ASSIGNMENTS)
    cli.add_argument("--host", choices=HOSTS, default=images.REMOTE)
    cli.add_argument("--device")
    cli.add_argument("--output", type=Path)
    op = cli.add_mutually_exclusive_group()
    op.add_argument("--replay", type=Path)
    op.add_argument("--port")
    opt = cli.parse_args()
    if opt.port:
        require(opt.output and opt.device, "new file and pseudonym required")
        print(capture(opt.output, opt.layout, opt.host, opt.device, opt.port))
    elif opt.replay:
        print(replay(opt.replay, opt.layout, opt.host))
    else:
        print(
            json.dumps(
                {
                    "image": identity(opt.layout, opt.host),
                    "physical": False,
                    "example": wire.frames(opt.layout)[2],
                },
                indent=2,
            )
        )
