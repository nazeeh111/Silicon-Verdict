"""Portable one-tile host transactions. Produce bytes only. No I/O or clock source."""

import argparse
import json
from typing import NamedTuple

MASK = (1 << 32) - 1
TOKEN = 0xAD
READS = (*range(8), *range(16, 27))
FAMILIES = ((0, 0), (0x35AC9E71, 0xAAAAAAAA), (0xCFFA9669, MASK))


class Trial(NamedTuple):
    family: int
    ones: int
    carry: int
    bypass: bool
    inhibit: bool

    def operands(self):
        if not (
            type(self.family) is int
            and 0 <= self.family < len(FAMILIES)
            and type(self.ones) is int
            and 0 <= self.ones <= 32
            and type(self.carry) is int
            and self.carry in (0, 1)
            and type(self.bypass) is type(self.inhibit) is bool
        ):
            raise ValueError("unknown common-input trial")
        a, high = FAMILIES[self.family]
        propagate = (1 << self.ones) - 1
        above = MASK & ~((2 << self.ones) - 1)
        return a, a ^ propagate ^ (high & above)

    def setting(self):
        return 15 | (128 if self.bypass else 0) | (64 if self.inhibit else 0)

    def writes(self):
        a, q = self.operands()
        commands = []
        for base, word in ((0x94, a), (0x90, q)):
            commands.extend(
                (base + j, b) for j, b in enumerate(word.to_bytes(4, "little"))
            )
        commands.append((0x98, self.carry))
        commands.extend([(0xC0, self.setting())] * 2)
        commands.extend([(0xC1, TOKEN)] * 4)
        return bytes(b for pair in commands for b in pair)

    def cycles(self):
        """Each item is reset_n, command, input byte and whether to sample the reply.

        The reply for a read belongs to the address before that clock advances.
        The hardware port and received waveform are deliberately unspecified.
        """
        body = self.writes()
        for _ in range(3):
            yield 0, 0, 0, False
        for address, value in zip(body[::2], body[1::2], strict=True):
            yield 1, address, value, False
        for address in READS:
            yield 1, address, 0, True

    def expected(self):
        a, q = self.operands()
        after = self.carry ^ int(not self.inhibit)
        v = after * MASK if self.bypass else (a + q + after) & MASK
        return (
            v.to_bytes(4, "little") * 2
            + a.to_bytes(4, "little")
            + bytes(
                [
                    0xA4 | 2 * self.carry | after,
                    self.setting(),
                    255 * after,
                    255 * after,
                    TOKEN,
                    2,
                    0xD4,
                ]
            )
        )

    def inspect(self, raw):
        """Return every discrepancy even if the controller status is invalid."""
        if type(raw) is not bytes or len(raw) != len(READS):
            raise ValueError("read all 19 bytes in order")
        expected = self.expected()
        return {
            "raw": raw.hex(),
            "expected": expected.hex(),
            "status": raw[18],
            "reference": int.from_bytes(raw[14:16], "little"),
            "lane_xor": [
                int.from_bytes(raw[i : i + 4], "little")
                ^ int.from_bytes(expected[i : i + 4], "little")
                for i in (0, 4)
            ],
            "errors": [
                addr for addr, u, v in zip(READS, raw, expected, strict=True) if u != v
            ],
        }


def trials():
    for family in range(len(FAMILIES)):
        for k in range(33):
            for carry in (0, 1):
                for bypass in (False, True):
                    for held in (True, False):
                        yield Trial(family, k, carry, bypass, held)


def commands():
    lines, results = [], []
    for i, trial in enumerate(trials()):
        request = trial.writes()
        reply = trial.expected().hex()
        lines.append(f"{i} {len(request) // 2} {request.hex()} {reply}\n")
        results.append([i, reply])
    return "".join(lines).encode(), results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index", type=int, choices=range(792), metavar="0..791", default=0)
    p.add_argument(
        "--reply",
        help="19 bytes in hexadecimal address order, for protocol inspection only",
    )
    args = p.parse_args()
    t = list(trials())[args.index]
    report = {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "trial": t._asdict(),
        "operands": t.operands(),
        "writes": t.writes().hex(),
        "reads": list(READS),
        "expected": t.expected().hex(),
        "clocks": len(list(t.cycles())),
    }
    if args.reply is not None:
        report["unverified_input"] = t.inspect(bytes.fromhex(args.reply))
    print(json.dumps(report, sort_keys=True))
