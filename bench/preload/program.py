"""Offline command compiler for the 124-bit Mixed and Swapped RTL interfaces."""

import argparse
import struct
from pathlib import Path

from . import verify as v

PATTERN = struct.Struct("BBBB")
RESET, WRITE, READ = 0, 1, 2
SOURCE = {
    "mixed": "778840a10eda31022024b2e385257426f3c2c8340815c624261dea12fa9a6eca",
    "swapped": "2d3abeb3c0b407a6d6668afe77d02f3cdc6a17415a97a3f42f134310e463c620",
}
MASK = 53257


def scan(p, q, ref, status):
    return (
        p.to_bytes(2, "little") * 4
        + bytes([q]) * 4
        + MASK.to_bytes(2, "little")
        + bytes([ref, status])
    ) * 2


def compile_cycle(order):
    """An action is (operation, command, input, expected output) in unsigned bytes."""
    v.require(order and order[0] == 0, "start from reset")
    actions = bytearray()
    answers = bytearray()

    def pulse(cmd, data, op=WRITE):
        actions.extend((op, cmd, data, 0))

    def observe(data, held):
        answers.extend(data)
        for j, value in enumerate(data):
            actions.extend((READ, j & 15, held, value))

    pulse(0, 0, RESET)
    pulse(0x1C, MASK & 255)
    pulse(0x1D, MASK >> 8)
    pulse(0x30, 0)
    for i, w in enumerate(order):
        a, b = w & 255, w >> 8
        observe(scan(w, b, 0, 0xA0), a)
        pulse(0x2F, a)
        p = (a * b) ^ MASK
        f = (37 * a + 45 * b) % 256
        observe(scan(p, f, a | 128, 0xA1), a)
        after = order[(i + 1) % len(order)]
        x, y = after & 255, after >> 8
        if p & 255 != x:
            pulse(0x40, x)
        if p >> 8 != y:
            pulse(0x41, y)
        if f != y:
            pulse(0x50, y)
        pulse(0x1E, 0)
        pulse(0x30, 0)
    observe(scan(0, 0, 0, 0xA0), 0)
    return bytes(actions), bytes(answers)


def layout(mode):
    from asic.mixed import design

    text = design.rtl(mode)
    v.require(v.digest(text) == SOURCE[mode], "unexpected mixed RTL")
    return text


def selected(order, doc, case):
    if case == "uniform":
        return order, doc["uniform"]
    mode, r, d, which = case.split("/")
    v.require(which in ("last_guarantee", "first_possible"), "select a boundary")
    matches = [
        k
        for k in doc["contiguous"]
        if (k["assignment"], str(k["shared_ppm"]), str(k["separate_ppm"]))
        == (mode, r, d)
    ]
    v.require(len(matches) == 1 and matches[0][which] is not None, "absent test")
    row = matches[0]
    n = row[which]["extra"]
    if not n:
        return order, row[which]
    w = row["repeated_word"]
    i = order.index(w)
    return order[:i] + [w] * n + order[i:], row[which]


def transcript(order, report):
    actions, values = compile_cycle(order)
    n = len(actions) // 4
    v.require(
        n == len(values) + report["cyclic_edges"] + report["startup_edges"]
        and len(values) == report["stopped_bytes"],
        "different physical interface counts",
    )
    record = {
        **v.FIXED,
        "source": SOURCE,
        "protocol": v.STUDY,
        "proof": v.WITNESS,
        "n_launches": len(order),
        "records": n,
        "edges": n - len(values),
        "read_bytes": len(values),
        "ordered_words": v.digest(v.encode(order)),
        "command_bytes": v.digest(actions),
        "reply_bytes": v.digest(values),
    }
    return actions, values, record


def readback_verdict(actions, reply):
    """Stop at the first mismatch, including in the second read of a slot."""
    v.require(len(actions) % 4 == 0, "truncated command")
    i = 0
    for j, (op, cmd, _, expected) in enumerate(PATTERN.iter_unpack(actions)):
        if op == READ:
            v.require(
                cmd == i % 16 and i < len(reply) and reply[i] == expected,
                f"read {i}, command {j}, slot {cmd}",
            )
            i += 1
        else:
            v.require(op in (RESET, WRITE) and not expected, "unknown edge")
    v.require(i == len(reply), "extra replies")
    return i


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--case",
        default="uniform",
        help="uniform or mode/shared_ppm/separate_ppm/first_possible or last_guarantee",
    )
    cli.add_argument(
        "--emit", type=Path, help="new directory for a passive binary plan"
    )
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    order, doc = v.audit()
    order, counts = selected(order, doc, args.case)
    commands, values, receipt = transcript(order, counts)
    body = v.package(receipt)
    path = v.HERE / "uniform.json"
    if args.record:
        v.require(args.case == "uniform", "save the uniform case only")
        with path.open("xb") as f:
            f.write(body)
    if args.case == "uniform":
        v.require(path.read_bytes() == body, "uniform command drift")
    if args.emit:
        args.emit.mkdir(parents=True, exist_ok=False)
        for name, blob in (
            ("commands.bin", commands),
            ("expected.bin", values),
            ("manifest.json", body),
        ):
            (args.emit / name).write_bytes(blob)
    print(body.decode("ascii"), end="")


if __name__ == "__main__":
    main()
