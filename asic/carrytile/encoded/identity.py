"""Discriminate the six F controllers in one logical readout, with a reciprocal check."""

import argparse
from itertools import combinations, product
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ..bypass.design import write
from . import mapping, pins
from .design import MODES, WIDTHS, WORD
from .visibility import ORDER

A = 0x0003FF7F
Q = 0x001C0000
MODES_AND_WIDTHS = tuple(product(MODES, WIDTHS))
EXPECTED = {0: 0x001FFF80, 8: 0x0020007F, 32: 0xFFE7FF7F}
SLOTS = (1, 2)


def search():
    """Replay the successful 14-bit carry construction. The witness proves optimality."""
    for prefix in range(1 << 14):
        if prefix.bit_count() < 8:
            continue
        a = 0x7F | (prefix << 8)
        q = ((~prefix) & 0x1FFF) << 8 | ((prefix >> 13) << 21)
        outputs = [(a + (q ^ ((1 << w) - 1)) + 1) & WORD for w in WIDTHS]
        if min((x ^ y).bit_count() for x, y in combinations(outputs, 2)) < 21:
            continue
        if min((x ^ q).bit_count() for x in outputs) >= 11:
            return a, q
    raise ValueError("no discriminator")


def signatures(setting):
    require(setting in SLOTS, "expected exactly one diagnostic enable")
    table = {}
    for i, mode in enumerate(MODES):
        for width in WIDTHS:
            value = (A + (Q ^ ((1 << width) - 1)) + 1) & WORD
            require(value == EXPECTED[width], "diagnostic arithmetic")
            words = [Q, Q]
            words[i ^ (setting - 1)] = value
            table[mapping.name(mode, width)] = words[0] + (words[1] << 32)
    require(len(set(table.values())) == 6, "ambiguous signatures")
    distances = [(x ^ y).bit_count() for x, y in combinations(table.values(), 2)]
    require(min(distances) == (2 * 32) // 3, "nonoptimal discriminator")
    return table


def identify(sample, setting):
    """Exact match only. Never correct a wrong bit or infer structure from a signature."""
    require(type(sample) is int and 0 <= sample < 1 << 64, "64-bit signature")
    matches = [name for name, value in signatures(setting).items() if value == sample]
    require(len(matches) == 1, "unrecognized response")
    return matches[0]


def request(setting):
    require(setting in SLOTS, "diagnostic setting")
    steps = [0x10000] * 3
    for base, word in ((0x94, A), (0x80, Q), (0x84, Q)):
        steps.extend(
            (0x30000 | ((base + i) << 8) | b)
            for i, b in enumerate(word.to_bytes(4, "little"))
        )
    steps.extend([0x39800, 0x3C000 | setting, 0x3C000 | setting])
    scan = [0x20000 | (a << 8) for a in ORDER]
    steps.extend([*scan, 0x3C1AD, 0x3C1AD, *scan])
    require(len(steps) == 128, "diagnostic length")
    # Bit zero in both lanes for the extra fixture checks. No expected words.
    return ("0 0\n" + "".join(f"{s:05x}\n" for s in steps)).encode()


def scan(setting, word):
    middle = bytes(8) + A.to_bytes(4, "little")
    pre = (
        Q.to_bytes(4, "little") * 2 + middle + bytes([0xA4, setting, 0, 0, 0, 0, 0xF1])
    )
    post = (
        word.to_bytes(8, "little")
        + middle
        + bytes([0xA5, setting, 255, 255, 0xAD, 0, 0xF4])
    )
    return pre + pre[::-1] + post + post[::-1]


def check_one(key, raw, phase):
    size = 108 if phase == "rtl" else 324
    require(
        phase in pins.PHASES and len(raw) == len(SLOTS) * size, "response inventory"
    )
    for i, setting in enumerate(SLOTS):
        reply = raw[i * size : (i + 1) * size]
        word = int.from_bytes(reply[54:62], "little")
        require(identify(word, setting) == key, "unexpected build")
        require(
            reply[:108] == scan(setting, word),
            "incorrect status, preload or reverse read",
        )
        if phase == "mapped":
            for lane in (0, 1):
                state = word & ~(1 << (32 * lane))
                altered = scan(setting, state)[54:]
                require(
                    reply[(lane + 1) * 108 : (lane + 2) * 108]
                    == altered + reply[54:108],
                    "fault and restore",
                )
    return digest(raw)


def report(folder, run):
    require(search() == (A, Q), "witness changed")
    program = b"".join(map(request, SLOTS))
    rows = {}
    for mode, width in MODES_AND_WIDTHS:
        key = mapping.name(mode, width)
        row = {}
        for phase in pins.PHASES:
            path = folder / (key + "-" + phase + ".bin")
            if run and not path.exists():
                raw, _, _ = pins.simulate(mode, width, phase, program, count=len(SLOTS))
                check_one(key, raw, phase)
                write(folder, {path.name: raw})
            row[phase] = check_one(key, path.read_bytes(), phase)
        rows[key] = {
            "samples": row,
            "rtl": digest(mapping.source(mode, width)),
            "mapped": mapping.recover(mapping.RECORDS, mode, width)[1]["net"],
        }
        print("Verified signature", key, flush=True)
    tables = {str(s): {n: f"{x:016x}" for n, x in signatures(s).items()} for s in SLOTS}
    data = formatted(
        {
            "schema": "sv-encoded-id-1",
            "registration": mapping.REGISTRATION,
            "evidence": "functional_verilog",
            "physical": False,
            "approved": False,
            "decision": "HOLD",
            "program_sha256": digest(program),
            "responses": tables,
            "single_transaction_minimum_distance": 21,
            "rows": rows,
        }
    )
    if run:
        write(folder, {"summary.json": data})
    require(data == (folder / "summary.json").read_bytes(), "identity summary changed")
    print("Checked six signatures per enable. Minimum distance 21. HOLD.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, help="run and record into a fresh directory")
    args = cli.parse_args()
    report(args.out or mapping.RECORDS / "identity", args.out is not None)
