"""Read a compiled pass without consulting its expected bytes as an oracle."""

import argparse
import hashlib
import json
from pathlib import Path

from . import verify as v

# At a stopped edge a scan addresses consecutive bytes. The observed byte
# is not known at compilation time, so compute it again from state below.
HEADER = bytes.fromhex("00000000 011c0900 011dd000 01300000")


def run(data, order, respond=None):
    v.require(
        order and order[0] == 0 and data.startswith(HEADER), "uninitialized cycle"
    )
    pos = len(HEADER)
    replies = hashlib.sha256()
    seen = 0
    pulses = 4
    state = [0, 0, 0, 0, 160]  # broadcast P low, P high, B, control, status

    def check_scans(held):
        nonlocal pos, seen
        block = data[pos : pos + 128]
        v.require(
            len(block) == 128
            and block[0::4] == b"\x02" * 32
            and block[1::4] == bytes(range(16)) * 2
            and block[2::4] == bytes([held]) * 32,
            "broken stopped scan",
        )
        lo, hi, f, control, status = state
        row = bytes([lo, hi] * 4 + [f] * 4 + [9, 208, control, status]) * 2
        v.require(row == block[3::4], "incorrect expected read")
        if respond is not None:
            v.require(row == respond[seen : seen + 32], "different observed byte")
        replies.update(row)
        seen += 32
        pos += 128

    def pulse(command, value):
        nonlocal pos, pulses
        v.require(
            data[pos : pos + 4] == bytes((1, command, value, 0)),
            "missing, extra or reordered pulse",
        )
        pos += 4
        pulses += 1

    for index, w in enumerate(order):
        b, a = divmod(w, 256)
        v.require(state == [a, b, b, 0, 160], "incorrect launch state")
        check_scans(a)
        pulse(47, a)
        # Compute the expected product one byte at a time, independently of
        # the command generator. The endpoints of all replicas must agree.
        top, bottom = divmod(state[0] * state[1], 256)
        state = [
            bottom ^ 9,
            top ^ 208,
            (a * 37 + state[2] * 45) & 255,
            ((a & 127) | 128),
            161,
        ]
        check_scans(a)
        next_b, next_a = divmod(order[(index + 1) % len(order)], 256)
        for j, wanted in enumerate((next_a, next_b, next_b)):
            if state[j] != wanted:
                pulse((64, 65, 80)[j], wanted)
                state[j] = wanted
        pulse(30, 0)
        state[3] = 0
        pulse(48, 0)
        state[4] = 160
    v.require(state == [0, 0, 0, 0, 160], "final state")
    check_scans(0)
    v.require(
        pos == len(data) and (respond is None or seen == len(respond)),
        "trailing records",
    )
    return {
        "records": pos // 4,
        "reply_bytes": replies.hexdigest(),
        "read_bytes": seen,
        "edges": pulses,
    }


def inspect(folder):
    manifest = json.loads((v.HERE / "uniform.json").read_bytes())
    order, details = v.audit()
    expected = details["uniform"]
    data = (folder / "commands.bin").read_bytes()
    response = (folder / "observed.bin").read_bytes()
    report = run(data, order, response)
    v.require(
        report == {k: manifest[k] for k in report}
        and v.digest(data) == manifest["command_bytes"]
        and expected["cyclic_edges"] + 4 == report["edges"]
        and expected["stopped_bytes"] == report["read_bytes"],
        "does not implement the declared tour",
    )
    print("Independent scan reader", report, "HOLD")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    inspect(cli.parse_args().folder)
