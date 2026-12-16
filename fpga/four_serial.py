"""Offline demonstration, archival replay and optional POSIX serial acquisition."""

import argparse
import hashlib
import json
import os
import re
import select
import sys
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from firmware import fourway as packet

EVIDENCE = ROOT / "fpga/four-evidence"
IMAGE = "silicon-verdict-fourway.bin"
DIGESTS = {
    "linux-x64": {
        "four": "94c556877c9ec937c29c6f008180fdbbccf14071830a57be51a3d03f186e9ad6",
        "exchange4": "31837a1abbf8f7be880138f8dfa679ac1892e5cdebee4f1c74916b91ef509db8",
    }
}
LABEL = "operator_declared_fpga_uart"
DEMO = "decoded_image_simulation"


def image(mode, host):
    packet.check(host in DIGESTS and mode in DIGESTS[host], "unknown bitstream")
    name = EVIDENCE / host / mode / IMAGE
    key = hashlib.sha256(name.read_bytes()).hexdigest()
    packet.check(key == DIGESTS[host][mode], "wrong bitstream")
    return key


def transcript(mode, host):
    """Read simulated UART output recovered from the archived packed image."""
    image(mode, host)
    text = json.loads((EVIDENCE / host / mode / "serial.json").read_bytes())["decoded"]
    rows = []
    for line in text.splitlines():
        if line.startswith("FRAME "):
            _, a, b = line.split()
            tx, rx = bytes.fromhex(a), bytes.fromhex(b)
            packet.verify(mode, tx, rx)
            rows.append((tx, rx))
    packet.check(
        "PASS 52 requests" in text and [tx for tx, _ in rows] == packet.requests(mode),
        "decoded simulation incomplete",
    )
    return rows


def unique(entries):
    d = {}
    for k, v in entries:
        packet.check(k not in d, "duplicate observation key")
        d[k] = v
    return d


def line(mode, host, device, key, tx, rx, tag):
    packet.check(
        tag in (LABEL, DEMO) and re.fullmatch(r"[A-Za-z0-9_-]{1,36}", device),
        "identity",
    )
    return {
        "evidence": tag,
        "schema": "sv-four-uart-1",
        "device": device,
        "layout": mode,
        "host": host,
        "image": key,
        "sequence": tx[1],
        "tx": tx.hex(),
        "rx": rx.hex(),
        "hardware_authenticated": False,
        "timing_measurement": False,
    }


def check(rows, mode, host, kind):
    key = image(mode, host)
    packet.check(len(rows) == 52, "incomplete run")
    unit = rows[0]["device"]
    for obs, tx in zip(rows, packet.requests(mode), strict=True):
        rx = bytes.fromhex(obs["rx"])
        packet.check(
            obs == line(mode, host, unit, key, tx, rx, kind)
            and type(obs["sequence"]) is int
            and obs["hardware_authenticated"] is obs["timing_measurement"] is False,
            "different evidence or order",
        )
        packet.verify(mode, tx, rx)
    return {
        "layout": mode,
        "image": key,
        "evidence": kind,
        "device": unit,
        "validated_replies": len(rows),
        "timing_measurement": False,
        "hardware_authenticated": False,
    }


def replay(path, mode, host):
    records = [
        json.loads(s, object_pairs_hook=unique) for s in path.read_text().splitlines()
    ]
    return check(records, mode, host, LABEL)


def demo(mode, host):
    key = image(mode, host)
    rows = [
        line(mode, host, "offline", key, t, r, DEMO) for t, r in transcript(mode, host)
    ]
    result = check(rows, mode, host, DEMO)
    result["examples"] = []
    for j in (2, 6, 10, 14):
        entry = rows[j]
        tx, rx = bytes.fromhex(entry["tx"]), bytes.fromhex(entry["rx"])
        result["examples"].append(
            {
                "request": tx.hex(),
                "reply": rx.hex(),
                "commands": packet.commands(mode, tx),
                "bytes": packet.verify(mode, tx, rx),
            }
        )
    return result


@contextmanager
def port(path):
    import termios

    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        old = termios.tcgetattr(fd)
        config = termios.tcgetattr(fd)
        config[:6] = [
            0,
            0,
            termios.CS8 | termios.CREAD | termios.CLOCAL,
            0,
            termios.B115200,
            termios.B115200,
        ]
        config[6][termios.VMIN] = config[6][termios.VTIME] = 0
        termios.tcsetattr(fd, termios.TCSANOW, config)
        try:
            time.sleep(0.02)
            termios.tcflush(fd, termios.TCIFLUSH)
            yield fd
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, old)
    finally:
        os.close(fd)


def transact(fd, tx, timeout=2.0):
    if os.write(fd, tx) != len(tx):
        raise OSError("short request")
    end = time.monotonic() + timeout
    result = bytearray()
    while len(result) < 28:
        remaining = end - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            break
        part = os.read(fd, 28 - len(result))
        if not part:
            break
        result.extend(part)
    return bytes(result)


def capture(mode, host, path, device, output):
    key = image(mode, host)
    packet.check(
        device and re.fullmatch(r"[A-Za-z0-9_-]{1,36}", device), "board pseudonym"
    )
    with output.open("x", encoding="utf-8") as writer, port(path) as fd:
        for tx in packet.requests(mode):
            rx = transact(fd, tx)
            entry = line(mode, host, device, key, tx, rx, LABEL)
            writer.write(json.dumps(entry, sort_keys=True) + "\n")
            writer.flush()
            packet.verify(mode, tx, rx)
    return replay(output, mode, host)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("layout", choices=packet.POSITIONS)
    p.add_argument("--host", default="linux-x64", choices=DIGESTS)
    p.add_argument("--device")
    p.add_argument("--output", type=Path)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--replay", type=Path)
    group.add_argument("--port")
    a = p.parse_args()
    if a.port:
        packet.check(
            a.output and a.device, "new output path and board pseudonym required"
        )
        record = capture(a.layout, a.host, a.port, a.device, a.output)
    elif a.replay:
        record = replay(a.replay, a.layout, a.host)
    else:
        record = demo(a.layout, a.host)
    print(json.dumps(record, indent=2))
