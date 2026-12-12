#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Silicon Verdict UART smoke test. No environment changes or device discovery."""
import argparse
import hashlib
import json
import os
import re
import select
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

BAUD = 115200
BROADCAST = 16
DEFAULTS = [(0, 0, 255, 1), (240, 17, 85, 170), (0, 255, 0, 0), (7, 8, 9, 10)]
IMAGE = Path(__file__).resolve().parents[1] / "build/fpga/silicon-verdict.bin"


def crc8(data):
    c = 0
    for byte in data:
        c ^= byte
        for _ in range(8):
            c = ((c << 1) ^ (7 if c & 128 else 0)) & 255
    return c


def framed(data):
    return bytes([*data, crc8(data)])


def request(tag, mode, vector):
    if mode not in (*range(15), BROADCAST) or len(vector) != 4:
        raise ValueError("expected lane 0..14 or broadcast and four byte values")
    return framed(bytes([0xD3, tag, mode, *vector]))


def expected(mode, vector):
    _, _, a, b = vector
    result = [a, a ^ b] + [(a + b) % 256] * 6 + [(3 * a + 5 * b) % 256] * 6 + [a ^ b]
    return [value if mode in (lane, BROADCAST) else 0
            for lane, value in enumerate(result)] + [8]


def evaluate(sent, received):
    """Classify transport failure separately from a verified response mismatch."""
    mode, vector = sent[2], list(sent[3:7])
    reference = expected(mode, vector)
    record = dict(tag=sent[1], mode=mode, vector=vector, request_hex=sent.hex(),
                  reply_hex=received.hex(), expected=reference)
    if len(received) != 24:
        return dict(record, status="incomplete")
    if crc8(received[:-1]) != received[-1]:
        return dict(record, status="bad_crc")
    if received[:7] != bytes([0x5C]) + sent[1:7]:
        return dict(record, status="unexpected_echo")
    lanes = list(received[7:23])
    wrong = [i for i, (x, y) in enumerate(zip(lanes, reference)) if x != y]
    return dict(record, lanes=lanes, mismatch_lanes=wrong,
                status="mismatch" if wrong else "ok")


def check_log(path):
    """Verify a homogeneous log offline. Integrity checks cannot authenticate a board."""
    identity, last_tag, rows = None, None, 0
    with path.open(encoding="utf-8") as stream:
        for rows, line in enumerate(stream, 1):
            try:
                row = json.loads(line)
                source = row["evidence"]
                if source == "fpga_simulation":
                    run = (source,)
                elif source == "fpga_uart":
                    run = (source, row["device_id"], row["operator_image_sha256"])
                    if (row["schema"] != "sv-uart-1" or row["nominal_hz"] != 12_000_000
                            or row["baud"] != BAUD or not run[1] or
                            not re.fullmatch("[0-9a-f]{64}", run[2])):
                        raise ValueError("unexpected board metadata")
                    if datetime.fromisoformat(row["utc"]).utcoffset() is None:
                        raise ValueError("missing UTC offset")
                else:
                    raise ValueError("unknown evidence type")
                if identity is not None and run != identity:
                    raise ValueError("mixed sources")
                sent = bytes.fromhex(row["request_hex"])
                if len(sent) != 8 or request(sent[1], sent[2], sent[3:7]) != sent:
                    raise ValueError("bad request")
                if last_tag is not None and sent[1] != (last_tag + 1) % 256:
                    raise ValueError("nonconsecutive tag")
                actual = evaluate(sent, bytes.fromhex(row["reply_hex"]))
                if actual["status"] != "ok":
                    raise ValueError(actual["status"])
                if any(row[key] != value for key, value in actual.items()):
                    raise ValueError("decoded fields differ from bytes")
                identity, last_tag = run, sent[1]
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"{path} line {rows} failed ({exc})") from exc
    if not rows:
        raise ValueError("empty UART log")
    return dict(evidence=identity[0], verified_replies=rows, board_authenticated=False)


@contextmanager
def uart(path):
    import termios
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        saved = termios.tcgetattr(fd)
        attr = termios.tcgetattr(fd)
        attr[:6] = [0, 0, termios.CS8 | termios.CREAD | termios.CLOCAL, 0,
                    termios.B115200, termios.B115200]
        attr[6][termios.VMIN], attr[6][termios.VTIME] = 0, 0
        termios.tcsetattr(fd, termios.TCSANOW, attr)
        try:
            time.sleep(0.02)  # longer than one reply or a partial request timeout
            termios.tcflush(fd, termios.TCIFLUSH)
            yield fd
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, saved)
    finally:
        os.close(fd)


def transact(fd, packet, timeout=1.0):
    if os.write(fd, packet) != len(packet):
        raise OSError("short UART write")
    deadline = time.monotonic() + timeout
    reply = bytearray()
    while len(reply) < 24:
        wait = deadline - time.monotonic()
        if wait <= 0 or not select.select([fd], [], [], wait)[0]:
            break
        part = os.read(fd, 24 - len(reply))
        if not part:
            break
        reply.extend(part)
    return bytes(reply)


def byte(value):
    n = int(value, 0)
    if not 0 <= n <= 255:
        raise argparse.ArgumentTypeError("byte outside 0..255")
    return n


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--plan", action="store_true", help="show expected bytes only")
    source.add_argument("--check", type=Path, help="check saved JSONL bytes offline")
    source.add_argument("--port", help="operator-selected POSIX serial port")
    parser.add_argument("--out", type=Path, help="new JSONL capture path")
    parser.add_argument("--device-id", help="operator-assigned board and revision ID")
    parser.add_argument("--image", type=Path, default=IMAGE, help="operator's local bitstream")
    parser.add_argument("--lane", type=int, choices=range(15), default=None)
    parser.add_argument("--vector", type=byte, metavar=("A0", "B0", "A1", "B1"),
                        nargs=4, action="append", help="repeatable, decimal or 0x bytes")
    args = parser.parse_args()
    if args.check:
        if args.out or args.device_id or args.vector or args.lane is not None:
            parser.error("--check takes a single saved JSONL file")
        try:
            print(json.dumps(check_log(args.check)))
        except ValueError as exc:
            parser.error(str(exc))
        return 0
    mode = BROADCAST if args.lane is None else args.lane
    packets = [request(i % 256, mode, vector)
               for i, vector in enumerate(args.vector or DEFAULTS)]
    if args.plan:
        if args.out or args.device_id:
            parser.error("--out and --device-id are only used with --port")
        for packet in packets:
            print(json.dumps(dict(evidence="plan", request_hex=packet.hex(),
                                  expected=expected(mode, packet[3:7]))))
        return 0
    if not args.device_id or not args.out:
        parser.error("--port requires --device-id and --out")
    image_digest = hashlib.sha256(args.image.read_bytes()).hexdigest()
    if args.image == IMAGE:
        meta = json.loads(args.image.with_name("summary.json").read_text())
        if (meta.get("status") != "built" or
                meta.get("artifact_sha256", {}).get(args.image.name) != image_digest):
            parser.error("default bitstream does not match a completed build")
    if args.out.exists():
        parser.error("refusing to overwrite a capture")
    with uart(args.port) as fd, args.out.open("x", encoding="utf-8") as out:
        for packet in packets:
            metadata = dict(schema="sv-uart-1", evidence="fpga_uart", device_id=args.device_id,
                            operator_image_sha256=image_digest, nominal_hz=12_000_000,
                            baud=BAUD, utc=datetime.now(timezone.utc).isoformat())
            try:
                result = evaluate(packet, transact(fd, packet))
            except OSError as error:
                result = dict(status="io_error", request_hex=packet.hex(), error=str(error))
            print(json.dumps({**metadata, **result}, sort_keys=True), file=out, flush=True)
            print(packet.hex(), result["status"], result.get("lanes", []))
            if result["status"] != "ok":
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
