"""Enumerate and freeze the serial challenge population before simulation."""

import argparse
import csv
import io
from pathlib import Path

from ..check import MODES, need, sha
from . import archive, simulate

PLAN = "853b14ac61588e225293bbb2ef12d96a74e464f9"
CONTRACT = "f5273c08bf6cc97d9f571823a96c8b92952582568aa9331b3665f2bd41ea6b03"
HERE = Path(__file__).resolve().parent
PATH = HERE / "wire-inputs.csv"
EXPECTED = {"four": (12, 1542), "exchange4": (10, 2176)}
FIELDS = [
    "mode",
    "left",
    "right",
    "arm",
    "first",
    "second",
    "record",
    "run",
    "tag",
    "a",
    "q",
    "bytes",
]
ONE = int.from_bytes(b"\x01" * 65536, "little")


def nonzero(word):
    # Each bit at 8*j sees exactly the eight bits of byte j.
    for shift in (1, 2, 4):
        word |= word >> shift
    return word & ONE


def qualifying(columns, rows):
    a = int.from_bytes(bytes(range(256)) * 256, "little")
    want = int.from_bytes(
        bytes((21 * x + 25 * y) % 256 for y in range(256) for x in range(256)),
        "little",
    )
    words = [int.from_bytes(c, "little") for c in columns]
    for i, (left, right, *ids) in enumerate(rows):
        if right == 0:
            continue
        values = [words[k] for k in ids]
        mismatch = (values[8] ^ a) | (values[9] ^ a ^ (ONE * 255))
        for v in values[1:8]:
            mismatch |= values[0] ^ v
        selected = nonzero(values[0] ^ want) & ~nonzero(mismatch)
        if selected:
            inputs = []
            while selected:
                bit = selected & -selected
                index = (bit.bit_length() - 1) // 8
                inputs.append(index)
                selected ^= bit
            yield left, right, i, inputs


def rows_for(mode):
    cols, rows, _, _ = archive.inputs(mode)
    need(simulate.CASES == [tuple(row[:2]) for row in rows], "case order")
    count = groups = run = 0
    for left, right, i, indices in qualifying(cols, rows):
        groups += 1
        count += len(indices)
        # Controls are in separate fresh processes, even if their bytes agree.
        for arm, record, inputs in (
            ("both", i, indices),
            ("neither", 0, indices[:1]),
            ("left", left, indices[:1]),
            ("right", right, indices[:1]),
        ):
            u, v, *keys = rows[record]
            for j, address in enumerate(inputs):
                tag = j % 128
                if not tag:
                    run += 1
                a, q = address & 255, address >> 8
                data = bytes(cols[k][address] for k in keys)
                if arm == "both":
                    need(
                        data[:8] == data[:1] * 8
                        and data[0] != (21 * a + 25 * q) % 256
                        and data[8:] == bytes([a, 255 - a]),
                        "invalid challenge",
                    )
                yield mode, left, right, arm, u, v, record, run, tag, a, q, data.hex()
    need(EXPECTED[mode] == (groups, count), "wrong population")


def schedule():
    need(sha((HERE / "wire-plan.md").read_bytes()) == CONTRACT, "changed protocol")
    buf = io.StringIO(newline="")
    csv_out = csv.writer(buf, lineterminator="\n")
    csv_out.writerow(FIELDS)
    for mode in MODES:
        csv_out.writerows(rows_for(mode))
    return buf.getvalue().encode("ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    options = parser.parse_args()
    raw = schedule()
    if options.record:
        with PATH.open("xb") as stream:
            stream.write(raw)
    need(raw == PATH.read_bytes(), "different predeclared serial inputs")
    print(len(raw.splitlines()) - 1, "transactions", sha(raw), "no wire results")
