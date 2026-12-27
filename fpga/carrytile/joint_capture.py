"""Prepare or replay the paired FPGA UART plan. Only capture opens a named port."""

import argparse
import json
import re
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import acquire, joint


def forecast(mode, board, scope):
    require(
        isinstance(board, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,32}", board),
        "board pseudonym",
    )
    require(
        mode in joint.wire.LAYOUTS and scope in ("examples", "all"),
        "unknown mode or scope",
    )
    image, _ = joint.bind(mode)
    indices = joint.PINS if scope == "examples" else range(joint.COUNT)
    planned = []
    for i in indices:
        loads, scans = joint.inputs()[i]
        req = joint.frame(mode, i, loads)
        response = joint.wire.expected(mode, req)
        require(response[19:-1] == joint.projection(scans), "projection mismatch")
        planned.append([req.hex(), response.hex()])
    return {
        "schema": "sv-joint-board-intent-1",
        "board": board,
        "mode": mode,
        "scope": scope,
        "image_sha256": digest(image),
        "nominal_clock_hz": 12000000,
        "baud": 115200,
        "format": "8N1",
        "expected": planned,
        "source_gate_reads": joint.NORMAL,
        "menu_offsets": joint.OFFSETS,
        "expected_extra_edges": 2,
        "stop": "first invalid reply",
        "physical": False,
        "timing_evidence": False,
        "silicon_evidence": False,
        "approved": False,
    }


def read(path, stamp):
    payload = path.read_bytes()
    require(digest(payload) == stamp, "plan hash")
    doc = json.loads(payload)
    require(
        payload == formatted(forecast(doc["mode"], doc["board"], doc["scope"])),
        "modified plan",
    )
    return doc


def report(plan, stamp, kind, payload):
    verdict = acquire.review(payload, plan, stamp, kind)
    error = verdict["first_error"]
    if error:
        req = bytes.fromhex(plan["expected"][error["index"]][0])
        error["sequence"] = int.from_bytes(req[2:4], "little")
    verdict.update(
        scope=plan["scope"],
        evidence="functional_transport_only",
        approved=False,
        decision="HOLD",
    )
    return verdict


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    create = sub.add_parser("plan")
    create.add_argument("mode", choices=joint.wire.LAYOUTS)
    create.add_argument("plan", type=Path)
    create.add_argument("--board", required=True, help="pseudonym only")
    create.add_argument("--scope", choices=("examples", "all"), default="examples")
    for action in ("capture", "replay"):
        task = sub.add_parser(action)
        task.add_argument("plan", type=Path)
        task.add_argument("raw", type=Path)
        task.add_argument("--sha256", required=True)
        if action == "capture":
            task.add_argument("--port", required=True)
        else:
            task.add_argument(
                "--loopback", action="store_true", help="require a software transcript"
            )
    args = cli.parse_args()
    if args.action == "plan":
        data = forecast(args.mode, args.board, args.scope)
        raw = formatted(data)
        with args.plan.open("xb") as dest:
            dest.write(raw)
        result = {
            "sha256": digest(raw),
            "requests": len(data["expected"]),
            "image_sha256": data["image_sha256"],
            "decision": "HOLD",
        }
    else:
        doc = read(args.plan, args.sha256)
        source = acquire.HARDWARE
        if args.action == "capture":
            with args.raw.open("xb") as stream, acquire.port(args.port) as fd:
                acquire.capture_fd(fd, stream, doc, args.sha256, source)
        elif args.loopback:
            source = acquire.LOOP
        result = report(doc, args.sha256, source, args.raw.read_bytes())
    print(json.dumps(result, sort_keys=True, indent=2))
    if result.get("first_error"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
