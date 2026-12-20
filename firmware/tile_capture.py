"""Generate a stopped-clock command stream for the two-lane ASIC. No device I/O."""

import argparse
import json
from typing import NamedTuple

from firmware.carrytile import TOKEN, Trial, trials

ADDRESSES = tuple(range(27))
ORDER = ADDRESSES + ADDRESSES[::-1]
FIRE = (0xC1, TOKEN)
BURSTS = {
    "omitted": (),
    "short": (FIRE,),
    "complete": (FIRE, FIRE),
    "long": (FIRE, FIRE, FIRE),
    "interrupted": (FIRE, (0, 0)),
}
SIZE = len(ORDER) * 2


class Step(NamedTuple):
    """One full pulse with stable inputs, or one address held at clock low."""

    reset_n: int
    edge: bool
    op: int
    data: int

    def encode(self):
        # First nibble holds {reset_n, pulse}. No edge on an address change.
        return f"{2 * self.reset_n + self.edge:x}{self.op:02x}{self.data:02x}\n"


def preload(case: Trial):
    """Three synchronous resets, eight operand bytes, carry and two arms."""
    if type(case) is not Trial:
        raise ValueError("expected one common-input trial")
    writes = case.writes()
    if len(writes) != 30 or writes[22:] != bytes(FIRE) * 4:
        raise ValueError("unexpected four-edge source protocol")
    return (Step(0, True, 0, 0),) * 3 + tuple(
        Step(1, True, *writes[i : i + 2]) for i in range(0, 22, 2)
    )


def sequence(case: Trial, history="complete"):
    """Reset and preload afresh even when repeating a history."""
    if history not in BURSTS:
        raise ValueError("unknown launch history")
    scan = tuple(Step(1, False, addr, 0) for addr in ORDER)
    burst = tuple(Step(1, True, *cmd) for cmd in BURSTS[history])
    return preload(case) + scan + burst + scan


def schedule():
    """Return the stimulus as hex lines compatible with the functional bench."""
    return "".join(
        step.encode()
        for case in trials()
        for history in BURSTS
        for step in sequence(case, history)
    ).encode("ascii")


def banks(record: bytes):
    """Split a raw record. Preserve the original order on disk and report instability."""
    if type(record) is not bytes or len(record) != SIZE:
        raise ValueError(f"need {SIZE} stopped read bytes")
    n = len(ADDRESSES)
    pre, pre_back, post, post_back = (record[i : i + n] for i in range(0, SIZE, n))
    if pre != pre_back[::-1] or post != post_back[::-1]:
        raise ValueError("different forward and backward scans")
    return pre, post


def inspect(data):
    """Decode a single bank without altering nonuniform reference bits."""
    if type(data) is not bytes or len(data) != len(ADDRESSES):
        raise ValueError("expected a 27-byte bank")
    return {
        "lane": [int.from_bytes(data[i : i + 4], "little") for i in (0, 4)],
        "reserved": data[8:16].hex(),
        "a": int.from_bytes(data[16:20], "little"),
        "carry": data[20],
        "setting": data[21],
        "reference": int.from_bytes(data[22:24], "little"),
        "token": data[24],
        "extra": data[25],
        "status": data[26],
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--index", type=int, choices=range(792), metavar="0..791", default=253
    )
    ap.add_argument("--history", choices=list(BURSTS), default="complete")
    ap.add_argument("--readout", help="optional unverified 108-byte record as hex")
    args = ap.parse_args()
    case = tuple(trials())[args.index]
    steps = sequence(case, args.history)
    result = {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "trial": case._asdict(),
        "index": args.index,
        "history": args.history,
        "preload": [step._asdict() for step in steps[:14]],
        "scan_before_and_after": list(ORDER),
        "burst": [step._asdict() for step in steps[14 + len(ORDER) : -len(ORDER)]],
        "steps": len(steps),
        "samples": SIZE,
    }
    if args.readout is not None:
        result["unverified"] = [
            inspect(bank) for bank in banks(bytes.fromhex(args.readout))
        ]
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
