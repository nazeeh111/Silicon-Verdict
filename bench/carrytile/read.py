"""Read stopped-clock captures by byte offset, independently of the RTL and driver."""

import argparse
import json
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from struct import pack

HERE = Path(__file__).resolve().parent
REGISTRATION = "023726483494802dc839f46e16837114e28b1bc6"
PLAN = "635bace00f2d8614d2517a4e80673627999c8fc61329438785158e5db5dcd412"
TRIALS = 3 * 33 * 2 * 2 * 2
HISTORIES = ("omitted", "short", "complete", "long", "interrupted")
NREAD = 27
SIZE = NREAD * 4
STRIDE = SIZE * len(HISTORIES)
MASK = 0xFFFFFFFF
GROUPS = {
    "carrytile": ("carrytile", "carryfliptile"),
    "carryrace": ("carryrace", "carryfliprace"),
    "carrybase": ("carrybase", "carryflipbase"),
}
MODELS = ("alias", "cells", "routed")


def digest(raw):
    return sha256(raw).hexdigest()


def require(condition, label):
    if not condition:
        raise ValueError(label)


def decode(index):
    """Derive the operands from the linear index, setting Q one bit at a time."""
    require(type(index) is int and 0 <= index < TRIALS, "invalid index")
    f, k = divmod(index // 8, 33)
    a = (0, 0x35AC9E71, 0xCFFA9669)[f]
    q = 0
    for bit in range(32):
        # Below the stop, A and Q differ. At the stop they agree.
        # Above, family f toggles no bits, odd bits or all bits.
        invert = bit < k or (bit > k and (f == 2 or (f == 1 and bit % 2 == 1)))
        q |= (((a >> bit) & 1) ^ int(invert)) << bit
    initial = (index >> 2) & 1
    bypass = bool(index & 2)
    change = index & 1
    setting = 0x0F + 0x80 * bypass + 0x40 * (1 - change)
    return a, q, initial, change, bypass, setting


def truth(index, history):
    """Independent pre/post state of the digital machine. Zero propagation delay."""
    require(history in HISTORIES, "invalid history")
    a, q, init, change, bypass, setting = decode(index)
    started = history != "omitted"
    captured = history in ("complete", "long")
    final = init ^ (change if started else 0)
    value = q
    if captured:
        value = final * MASK if bypass else (a + q + final) & MASK
    previous = init if started else 0
    state = dict(zip(HISTORIES, (0xD1, 0xD2, 0xD4, 0xD4, 0xD8), strict=True))[history]
    return pack(
        "<II8xIBBHBBB",
        value,
        value,
        a,
        0xA4 | (previous << 1) | final,
        setting,
        0xFFFF if captured and final else 0,
        0xAD if captured else 0,
        int(history == "long"),
        state,
    )


def record(raw, index, history):
    """Keep both scans of both banks in the order seen by the test bench."""
    offset = index * STRIDE + HISTORIES.index(history) * SIZE
    return raw[offset : offset + SIZE]


def checked(record_bytes, index, history):
    require(len(record_bytes) == SIZE, f"short record at {index} {history}")
    banks = []
    for phase, label, start in (
        ("before", "omitted", 0),
        ("after", history, 2 * NREAD),
    ):
        bank = record_bytes[start : start + NREAD]
        back = record_bytes[start + NREAD : start + 2 * NREAD][::-1]
        expected = truth(index, label)
        if bank != back or bank != expected:
            bad = [
                f"{j:02X}={x:02X}/{y:02X} expected {z:02X}"
                for j, (x, y, z) in enumerate(zip(bank, back, expected, strict=True))
                if x != y or x != z
            ]
            raise ValueError(f"{index} {history} {phase} " + ", ".join(bad))
        banks.append(bank)
    return tuple(banks)


def distinguish(post):
    """A fixed address set must separate every history pair in every trial."""
    singles = {}
    pairs = set(combinations(range(NREAD), 2))
    for i, banks in enumerate(post):
        for x, y in combinations(HISTORIES, 2):
            shared = [
                j
                for j, (a, b) in enumerate(zip(banks[x], banks[y], strict=True))
                if a == b
            ]
            if len(singles) != NREAD:
                for j in shared:
                    singles.setdefault(f"{j:02X}", [i, x, y, banks[x][j]])
            pairs = {(a, b) for a, b in pairs if a not in shared or b not in shared}
    return {
        "single_failures": dict(sorted(singles.items())),
        "working_singles": [
            f"{j:02X}" for j in range(NREAD) if f"{j:02X}" not in singles
        ],
        "working_pairs": [[f"{a:02X}", f"{b:02X}"] for a, b in sorted(pairs)],
    }


def analyze(raw):
    """All 792 trials per layout. No pooling of layouts or models."""
    require(
        type(raw) is bytes and len(raw) == TRIALS * STRIDE, "missing or extra bytes"
    )
    post = [
        {h: checked(record(raw, i, h), i, h)[1] for h in HISTORIES}
        for i in range(TRIALS)
    ]
    aliases = {}
    status, extra = {}, {}
    for h in HISTORIES:
        if h == "complete":
            continue
        arithmetic = [i for i, b in enumerate(post) if b[h][:8] == b["complete"][:8]]
        aliases[h] = {
            "count": len(arithmetic),
            "addition": [i for i in arithmetic if not i & 2],
            "bypass": [i for i in arithmetic if i & 2],
        }
        status[h] = sum(post[i][h][26] == 0xD4 for i in arithmetic)
        extra[h] = sum(
            post[i][h][26] == 0xD4 and post[i][h][25] == 0 for i in arithmetic
        )
    return {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "plan": PLAN,
        "registration": REGISTRATION,
        "records": len(post) * len(HISTORIES),
        "bytes": len(raw),
        "sha256": digest(raw),
        "arithmetic_matches": aliases,
        "also_done": status,
        "also_done_and_no_extra": extra,
        "byte_test": distinguish(post),
    }


def brief(report):
    return {
        "bytes": report["bytes"],
        "sha256": report["sha256"],
        "physical": False,
        "matching_result": {
            h: v["count"] for h, v in report["arithmetic_matches"].items()
        },
        "also_done": report["also_done"],
        "also_done_and_no_extra": report["also_done_and_no_extra"],
        "singles": report["byte_test"]["working_singles"],
        "pairs": report["byte_test"]["working_pairs"],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path, help="complete 427,680-byte simulation file")
    p.add_argument(
        "--all", action="store_true", help="include every index and single-byte witness"
    )
    args = p.parse_args()
    result = analyze(args.raw.read_bytes())
    print(json.dumps(result if args.all else brief(result), indent=2))


if __name__ == "__main__":
    main()
