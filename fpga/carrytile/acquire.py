"""Freeze a functional plan, acquire untrusted bytes or replay a published transcript.

Only capture opens an operator-specified port. No command programs a device.
"""

import argparse
import json
import os
import re
import select
import time
from pathlib import Path

from firmware import tile_link as wire
from fpga.four_serial import port
from manufacturing.records import digest, formatted, require

HARDWARE = "operator_declared_fpga_uart"
LOOP = "software_loopback"
DECODED = "decoded_image_simulation"
REQUEST = 20
REPLY = 39


def verifier(standalone):
    if standalone:
        from . import published as check
    else:
        from . import check

    return check


def forecast(mode, board, *, standalone=False):
    check = verifier(standalone)

    require(
        type(board) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,32}", board),
        "board pseudonym",
    )
    require(mode in wire.LAYOUTS, "unknown image")
    files = check.material(mode)
    summary = check.audit(mode, files)
    expected = json.loads(files["frames.json"])["sessions"]
    return {
        "schema": "sv-tiles-uart-plan-1",
        "mode": mode,
        "board": board,
        "image_sha256": summary["files"]["controller.bin"],
        "image_run": check.PINS[mode.replace("flip", "")]["run"],
        "nominal_clock_hz": 12000000,
        "baud": 115200,
        "format": "8N1",
        "request_bytes": REQUEST,
        "reply_bytes": REPLY,
        "order": "wait for each complete reply",
        "stop": "first invalid response",
        "prediction": "complete in-order equality of every reply",
        "physical": False,
        "timing_evidence": False,
        "approved": False,
        "expected": expected,
    }


def open_plan(path, stamp, *, standalone=False):
    doc = path.read_bytes()
    require(
        re.fullmatch("[a-f0-9]{64}", stamp) and digest(doc) == stamp,
        "invalid plan hash",
    )
    plan = json.loads(doc)
    require(
        doc == formatted(forecast(plan["mode"], plan["board"], standalone=standalone)),
        "changed prediction",
    )
    return plan


def encode(stamp, kind, i, sent, raw, state):
    require(kind in (HARDWARE, LOOP), "unknown source")
    return (
        json.dumps(
            {
                "schema": "sv-tiles-exchange-1",
                "plan": stamp,
                "index": i,
                "source": kind,
                "request": sent.hex(),
                "response": raw.hex(),
                "link": state,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def transfer(fd, request, timeout):
    """One bounded exchange. Preserve any partial reply including a possible extra byte."""
    deadline = time.monotonic() + timeout
    observed = bytearray()
    try:
        if select.select([fd], [], [], 0)[0]:
            return os.read(fd, REPLY + 1), "stale-input"
        left = request
        while left:
            delay = deadline - time.monotonic()
            if delay <= 0 or not select.select([], [fd], [], delay)[1]:
                return b"", "write-timeout"
            n = os.write(fd, left)
            if not n:
                return b"", "short-write"
            left = left[n:]
        while len(observed) < REPLY:
            delay = deadline - time.monotonic()
            if delay <= 0 or not select.select([fd], [], [], delay)[0]:
                return bytes(observed), "timeout"
            chunk = os.read(fd, REPLY + 1 - len(observed))
            if not chunk:
                return bytes(observed), "disconnect"
            observed.extend(chunk)
        if len(observed) == REPLY and select.select([fd], [], [], 0.002)[0]:
            observed.extend(os.read(fd, 1))
        return bytes(observed), "ok" if len(observed) == REPLY else "overflow"
    except OSError:
        return bytes(observed), "io-error"


def evaluate(mode, sent, raw, status):
    if status != "ok":
        return {"status": status}
    try:
        data = wire.inspect(mode, sent, raw)
    except ValueError:
        return {"status": "invalid-frame"}
    return {
        "status": "bank-mismatch" if data["mismatches"] else "ok",
        "mismatches": data["mismatches"],
    }


def capture_fd(fd, out, plan, stamp, kind, timeout=2):
    require(digest(formatted(plan)) == stamp, "unbound plan")
    for i, (request, _) in enumerate(plan["expected"]):
        sent = bytes.fromhex(request)
        raw, status = transfer(fd, sent, timeout)
        out.write(encode(stamp, kind, i, sent, raw, status))
        out.flush()
        if evaluate(plan["mode"], sent, raw, status)["status"] != "ok":
            break


def credible(state, size):
    """Reject a label impossible for the bounded read and write implementation."""
    if state == "ok":
        return size == REPLY
    if state in ("write-timeout", "short-write"):
        return size == 0
    if state in ("disconnect", "timeout"):
        return size < REPLY
    if state == "overflow":
        return size == REPLY + 1
    if state == "io-error":
        return size <= REPLY
    return state == "stale-input" and size <= REPLY + 1


def review(rows, plan, stamp, kind):
    require(digest(formatted(plan)) == stamp, "changed plan")
    lines = rows.splitlines(keepends=True)
    expected = plan["expected"]
    require(0 < len(lines) <= len(expected), "empty or surplus transcript")
    requests = []
    replies = []
    error = None
    for i, body in enumerate(lines):
        item = json.loads(body)
        tx = bytes.fromhex(expected[i][0])
        raw = bytes.fromhex(item["response"])
        state = item["link"]
        require(
            credible(state, len(raw))
            and body == encode(stamp, kind, i, tx, raw, state),
            "transcript identity",
        )
        verdict = evaluate(plan["mode"], tx, raw, state)
        if verdict["status"] != "ok":
            require(i == len(lines) - 1, "data after a failed trial")
            error = {"index": i, **verdict}
            break
        require(raw.hex() == expected[i][1], "not the published response")
        requests.append(tx)
        replies.append(raw)
    require(error is not None or len(lines) == len(expected), "truncated without error")
    if requests:
        wire.verify_run(plan["mode"], requests, replies)
    return {
        "mode": plan["mode"],
        "source": kind,
        "board": plan["board"],
        "plan_sha256": stamp,
        "image_sha256": plan["image_sha256"],
        "log_sha256": digest(rows),
        "matched": len(replies),
        "total": len(expected),
        "first_error": error,
        "complete_match": error is None,
        "hardware_authenticated": False,
        "timing_evidence": False,
        "silicon_evidence": False,
    }


def demo(mode, *, standalone=False):
    check = verifier(standalone)

    files = check.material(mode)
    header = check.audit(mode, files)
    rows = json.loads(files["frames.json"])["decoded"]
    return {
        "mode": mode,
        "source": DECODED,
        "hardware_authenticated": False,
        "timing_evidence": False,
        "silicon_evidence": False,
        "image_sha256": header["files"]["controller.bin"],
        "examples": [
            wire.inspect(mode, bytes.fromhex(x), bytes.fromhex(y)) for x, y in rows
        ],
    }


def main(*, standalone=False):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "capture", "replay", "demo"):
        p = commands.add_parser(name)
        if name in ("plan", "demo"):
            p.add_argument("layout", choices=wire.LAYOUTS)
        if name != "demo":
            p.add_argument("plan", type=Path)
        if name == "plan":
            p.add_argument("--board", required=True)
        if name in ("capture", "replay"):
            p.add_argument("--sha256", required=True)
            p.add_argument("raw", type=Path)
        if name == "capture":
            p.add_argument("--port", required=True)
        if name == "replay":
            p.add_argument("--loopback", action="store_true")
    arg = parser.parse_args()
    if arg.command == "demo":
        result = demo(arg.layout, standalone=standalone)
    elif arg.command == "plan":
        plan = forecast(arg.layout, arg.board, standalone=standalone)
        data = formatted(plan)
        with arg.plan.open("xb") as f:
            f.write(data)
        result = {
            "sha256": digest(data),
            "predictions": len(plan["expected"]),
            "hardware_verified": False,
        }
    else:
        plan = open_plan(arg.plan, arg.sha256, standalone=standalone)
        if arg.command == "capture":
            with arg.raw.open("xb") as stream, port(arg.port) as fd:
                capture_fd(fd, stream, plan, arg.sha256, HARDWARE)
        source = LOOP if getattr(arg, "loopback", False) else HARDWARE
        result = review(arg.raw.read_bytes(), plan, arg.sha256, source)
    print(json.dumps(result, indent=2))
    if result.get("first_error"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
