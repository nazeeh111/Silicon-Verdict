"""E-series acquisition. Only 'capture' touches an explicitly named POSIX port."""

import argparse
import json
import os
import re
import time
from contextlib import contextmanager
from pathlib import Path

from fpga.carrytile import acquire as transport
from manufacturing.records import digest, formatted, require

from . import protocol as wire
from . import replay

LABELS = {"fixture": transport.LOOP, "operator": transport.HARDWARE}


def plan(mode, board):
    require(
        type(board) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,32}", board),
        "use a board pseudonym",
    )
    summary, rows = replay.audit(mode, replay.material(mode))
    return {
        "schema": "sv-e-board-plan-1",
        "layout": mode,
        "board": board,
        "image_sha256": summary["files"]["controller.bin"],
        "build_commit": replay.SOURCE,
        "run": replay.RUN,
        "clock_hz": 12_000_000,
        "serial": "115200 8N1",
        "policy": "one request, one reply, stop on first error",
        "prediction": "in-order exact byte equality",
        "expected": rows["sessions"],
        "hardware_authenticated": False,
        "timing_evidence": False,
        "approved": False,
    }


def validate(blob, stamp):
    require(type(blob) is bytes and digest(blob) == stamp, "plan hash")
    doc = json.loads(blob)
    require(blob == formatted(plan(doc["layout"], doc["board"])), "prediction changed")
    return doc


def demo(mode):
    summary, rows = replay.audit(mode, replay.material(mode))
    return {
        "layout": mode,
        "source": transport.DECODED,
        "hardware_authenticated": False,
        "timing_evidence": False,
        "silicon_evidence": False,
        "image_sha256": summary["files"]["controller.bin"],
        "decoded": [
            {
                "i": int.from_bytes(tx[2:4], "little"),
                "setting": f"{tx[17]:02X}",
                "q0": rx[19:23][::-1].hex(),
                "q1": rx[23:27][::-1].hex(),
                "request": tx.hex(),
                "response": rx.hex(),
            }
            for tx, rx in (
                (bytes.fromhex(a), bytes.fromhex(b)) for a, b in rows["decoded"]
            )
        ],
    }


@contextmanager
def serial(path):
    """Leave pending RX bytes intact so the first transfer can reject stale input."""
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
            yield fd
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, old)
    finally:
        os.close(fd)


def capture_fd(fd, stream, doc, stamp, kind, timeout=2):
    require(
        digest(formatted(doc)) == stamp and kind in LABELS.values(), "capture identity"
    )
    for i, (request, ideal) in enumerate(doc["expected"]):
        tx = bytes.fromhex(request)
        raw, state = transport.transfer(fd, tx, timeout)
        stream.write(transport.encode(stamp, kind, i, tx, raw, state))
        stream.flush()
        if state != "ok" or raw.hex() != ideal:
            break


def review(doc, stamp, data, kind):
    require(digest(formatted(doc)) == stamp and kind in LABELS.values(), "log identity")
    rows = data.splitlines(keepends=True)
    require(0 < len(rows) <= len(doc["expected"]), "empty or extra rows")
    error = None
    for i, row in enumerate(rows):
        packet, ideal = doc["expected"][i]
        tx = bytes.fromhex(packet)
        observed = json.loads(row)
        state = observed["link"]
        rx = bytes.fromhex(observed["response"])
        require(
            transport.credible(state, len(rx))
            and row == transport.encode(stamp, kind, i, tx, rx, state),
            "incorrect source, row order, request or link status",
        )
        if state != "ok" or rx.hex() != ideal:
            require(i == len(rows) - 1, "continued after first error")
            error = {"index": i, "failure": state}
            if state == "ok":
                try:
                    item = wire.inspect(doc["layout"], tx, rx)
                except ValueError:
                    error["failure"] = "invalid-frame"
                else:
                    require(item["mismatches"], "disagreement between predictors")
                    error.update(failure="bank-mismatch", addresses=item["mismatches"])
            break
    require(error or len(rows) == len(doc["expected"]), "unexplained truncation")
    return {
        "board": doc["board"],
        "layout": doc["layout"],
        "source": kind,
        "image_sha256": doc["image_sha256"],
        "plan_sha256": stamp,
        "log_sha256": digest(data),
        "matched": len(rows) - int(error is not None),
        "total": len(doc["expected"]),
        "first_error": error,
        "complete_match": error is None,
        "hardware_authenticated": False,
        "timing_evidence": False,
        "silicon_evidence": False,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    for op in ("demo", "plan", "capture", "review"):
        q = sub.add_parser(op)
        if op in ("demo", "plan"):
            q.add_argument("mode", choices=wire.LAYOUTS)
        if op != "demo":
            q.add_argument("forecast", type=Path)
        if op == "plan":
            q.add_argument("--board", required=True)
        if op in ("capture", "review"):
            q.add_argument("log", type=Path)
            q.add_argument("--sha256", required=True)
        if op == "capture":
            q.add_argument("--port", required=True)
        if op == "review":
            q.add_argument("--source", choices=LABELS, required=True)
    a = p.parse_args()
    if a.action == "demo":
        result = demo(a.mode)
    elif a.action == "plan":
        doc = plan(a.mode, a.board)
        data = formatted(doc)
        with a.forecast.open("xb") as stream:
            stream.write(data)
        result = {
            "frames": len(doc["expected"]),
            "sha256": digest(data),
            "image_sha256": doc["image_sha256"],
            "approved": False,
        }
    else:
        doc = validate(a.forecast.read_bytes(), a.sha256)
        if a.action == "capture":
            with a.log.open("xb") as stream, serial(a.port) as fd:
                capture_fd(fd, stream, doc, a.sha256, transport.HARDWARE)
            kind = transport.HARDWARE
        else:
            kind = LABELS[a.source]
        result = review(doc, a.sha256, a.log.read_bytes(), kind)
    print(json.dumps(result, indent=2))
    if result.get("first_error"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
