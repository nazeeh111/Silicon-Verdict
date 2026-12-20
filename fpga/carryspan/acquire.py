"""Freeze and check one 544-request functional run for an external iCEBreaker.

Only the explicit capture subcommand touches a serial port. Replaying bytes
never authenticates the source or promotes a frame to a timing observation.
"""

import argparse
import json
import os
import re
import select
import time
from pathlib import Path

from firmware import carryspan as wire
from fpga.four_serial import port
from manufacturing.records import digest, formatted, require

from . import build, check

DECLARED = "operator_declared_fpga_uart"
LOOP = "software_loopback"
SCHEMA = "sv-span-functional-session-1"


def frames(mode):
    data = {k: (check.ROOT / mode / k).read_bytes() for k in build.ARTIFACTS}
    check.audit(mode, data)
    return json.loads(data["frames.json"])


def forecast(mode, board):
    require(
        type(board) is str and re.fullmatch("[A-Za-z0-9_-]{1,32}", board),
        "board pseudonym",
    )
    require(mode in wire.LAYOUTS, "layout")
    expected = frames(mode)["sessions"]
    return {
        "schema": "sv-span-functional-plan-1",
        "layout": mode,
        "board": board,
        "image_sha256": check.PINS[mode],
        "image_run": check.RUN,
        "serial": {
            "baud": 115200,
            "format": "8N1",
            "request_bytes": 27,
            "reply_bytes": 54,
        },
        "ordering": "one request, wait for one complete response",
        "prediction": "all replies match in order",
        "timing_evidence": False,
        "silicon_evidence": False,
        "expected": expected,
    }


def read_plan(path, stamp):
    payload = path.read_bytes()
    require(
        re.fullmatch("[a-f0-9]{64}", stamp) and digest(payload) == stamp,
        "wrong plan digest",
    )
    plan = json.loads(payload)
    require(
        payload == formatted(forecast(plan["layout"], plan["board"])),
        "plan or forecasts changed",
    )
    return plan


def row(stamp, kind, i, sent, observed, error):
    require(kind in {DECLARED, LOOP}, "unknown evidence")
    return {
        "schema": SCHEMA,
        "plan_sha256": stamp,
        "evidence": kind,
        "index": i,
        "request": sent.hex(),
        "response": observed.hex(),
        "link": error,
    }


def line(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":")).encode() + b"\n"


def transfer(fd, tx, timeout=2.0):
    # A little more than six milliseconds on the wire. Host latency is
    # unrelated to the launch-to-capture edge separation.
    received = bytearray()
    try:
        if os.write(fd, tx) != len(tx):
            return b"", "short-write"
        limit = time.monotonic() + timeout
        while len(received) < 54:
            left = limit - time.monotonic()
            if left <= 0 or not select.select([fd], [], [], left)[0]:
                return bytes(received), "timeout"
            fresh = os.read(fd, 55 - len(received))
            if not fresh:
                return bytes(received), "incomplete"
            received.extend(fresh)
        if len(received) == 54 and select.select([fd], [], [], 0.002)[0]:
            received.extend(os.read(fd, 1))
        return bytes(received), "ok" if len(received) == 54 else "overflow"
    except OSError:
        return bytes(received), "io-error"


def capture_fd(fd, out, plan, stamp, kind, timeout=2.0):
    for i, (tx, _) in enumerate(plan["expected"]):
        data = bytes.fromhex(tx)
        reply, status = transfer(fd, data, timeout)
        # Preserve the first failure, including a partial response, before
        # interpreting it. A new run needs a separate output file.
        out.write(line(row(stamp, kind, i, data, reply, status)))
        out.flush()
        require(status == "ok", f"serial {status} at index {i}")
        wire.verify(plan["layout"], data, reply)


def acquire(plan_path, stamp, output, device):
    plan = read_plan(plan_path, stamp)
    with output.open("xb") as out, port(device) as fd:
        capture_fd(fd, out, plan, stamp, DECLARED)
    return review(output, plan, stamp, DECLARED)


def review(output, plan, stamp, kind):
    require(digest(formatted(plan)) == stamp, "another plan")
    rows = output.read_bytes().splitlines(keepends=True)
    require(
        len(rows) == len(plan["expected"]) == 544, "incomplete or surplus responses"
    )
    requests = []
    replies = []
    for i, (body, (tx, rx)) in enumerate(zip(rows, plan["expected"], strict=True)):
        sent, reply = bytes.fromhex(tx), bytes.fromhex(rx)
        require(
            body == line(row(stamp, kind, i, sent, reply, "ok")),
            f"transcript mismatch at index {i}",
        )
        requests.append(sent)
        replies.append(reply)
    wire.verify_run(plan["layout"], requests, replies)
    return {
        "board": plan["board"],
        "evidence": kind,
        "layout": plan["layout"],
        "responses": len(replies),
        "plan_sha256": stamp,
        "observations_sha256": digest(b"".join(rows)),
        "hardware_authenticated": False,
        "timing_evidence": False,
        "silicon_evidence": False,
    }


def demo(mode):
    saved = frames(mode)
    packets = saved["decoded"]
    examples = []
    for a, b in packets:
        tx, rx = map(bytes.fromhex, (a, b))
        obs = wire.verify(mode, tx, rx)
        seq, x, y, carry, setting = wire.parse(mode, tx)
        examples.append(
            {
                "index": seq,
                "a": x,
                "initial": y,
                "carry": carry,
                "setting": setting,
                "after": obs["q"],
                "tap_bytes": obs["taps"],
            }
        )
    return {
        "layout": mode,
        "evidence": "decoded_image_simulation",
        "hardware_authenticated": False,
        "timing_evidence": False,
        "silicon_evidence": False,
        "replies": examples,
        "image_sha256": check.PINS[mode],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="cmd", required=True)
    for name in ("demo", "plan", "capture", "replay"):
        p = commands.add_parser(name)
        if name in ("demo", "plan"):
            p.add_argument("layout", choices=tuple(wire.LAYOUTS))
        else:
            p.add_argument("manifest", type=Path)
            p.add_argument("--sha256", required=True)
            p.add_argument("raw", type=Path)
        if name == "plan":
            p.add_argument("--board", required=True)
            p.add_argument("manifest", type=Path)
        if name == "capture":
            p.add_argument("--port", required=True)
    a = cli.parse_args()
    if a.cmd == "demo":
        report = demo(a.layout)
    elif a.cmd == "plan":
        payload = formatted(forecast(a.layout, a.board))
        with a.manifest.open("xb") as out:
            out.write(payload)
        report = {"sha256": digest(payload), "predicted_responses": 544, "measured": 0}
    elif a.cmd == "capture":
        report = acquire(a.manifest, a.sha256, a.raw, a.port)
    else:
        report = review(a.raw, read_plan(a.manifest, a.sha256), a.sha256, DECLARED)
    print(json.dumps(report, indent=2))
