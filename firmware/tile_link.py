"""Byte protocol for the two-lane iCEBreaker prototype. No serial port is opened."""

import argparse
import json
import struct

from firmware.carryspan import protect, require
from firmware.carrytile import MASK, READS, TOKEN, trials

LAYOUTS = {
    "carrytile": 0xB0,
    "carryfliptile": 0xB1,
    "carryrace": 0xB2,
    "carryfliprace": 0xB3,
    "carrybase": 0xB4,
    "carryflipbase": 0xB5,
}
METHODS = {
    "carrytile": (0, 1),
    "carryfliptile": (1, 0),
    "carryrace": (1, 2),
    "carryfliprace": (2, 1),
    "carrybase": (0, 2),
    "carryflipbase": (2, 0),
}
PAYLOAD = struct.Struct("<BBH3IBBB")
BANK = struct.Struct("<3I7B")


def request(mode, index, a, q0, q1, carry, setting=15, token=TOKEN, *, private=False):
    require(type(mode) is str and mode in LAYOUTS, "unknown permutation")
    require(type(private) is bool, "private flag")
    for value, limit in (
        (index, 65535),
        (a, MASK),
        (q0, MASK),
        (q1, MASK),
        (carry, 1),
        (setting, 255),
        (token, 255),
    ):
        require(type(value) is int and 0 <= value <= limit, "invalid payload")
    return protect(
        PAYLOAD.pack(
            165, LAYOUTS[mode], index, a, q0, q1, carry | 2 * private, setting, token
        )
    )


def parse(mode, packet):
    require(
        type(packet) is bytes and len(packet) == 20,
        "expected exactly twenty request bytes",
    )
    _, _, seq, a, x, y, control, setting, token = PAYLOAD.unpack(packet[:-1])
    args = (seq, a, x, y, control & 1, setting, token)
    private = bool(control & 2)
    require(
        packet == request(mode, *args, private=private), "request ID, form or checksum"
    )
    return (*args, private)


def bus(mode, packet):
    """Reconstruct the same complete reload as the direct ASIC bus experiment."""
    _, a, x, y, c, setting, token, private = parse(mode, packet)
    plan = [(148 + i, q) for i, q in enumerate(a.to_bytes(4, "little"))]
    for i in range(4):
        left = (x >> (8 * i)) & 255
        right = (y >> (8 * i)) & 255
        if left == right and not private:
            plan.append((144 + i, left))
        else:
            plan.extend([(128 + i, left), (132 + i, right)])
    plan.append((152, c))
    plan.extend([(192, setting)] * 2)
    plan.extend([(193, token)] * 4)
    return bytes(x for w in plan for x in w)


def expected(mode, packet):
    _, a, x, y, c, setting, token, _ = parse(mode, packet)
    target = c ^ int(not setting & 64)
    words = []
    for method, q in zip(METHODS[mode], (x, y), strict=True):
        nxt = MASK * target if setting & 128 else (q + a + target) & MASK
        words.append(nxt if setting & (1 << method) else q)
    body = BANK.pack(
        *words,
        a,
        164 + 2 * c + target,
        setting,
        255 * target,
        255 * target,
        token,
        2,
        212,
    )
    return protect(b"\x5a" + packet[1:-1] + body)


def inspect(mode, packet, response):
    """Distinguish an invalid envelope from a valid frame carrying an incorrect bank."""
    seq, *_ = parse(mode, packet)
    require(type(response) is bytes and len(response) == 39, "reply length")
    require(
        response[:19] == b"\x5a" + packet[1:-1] and protect(response[:-1]) == response,
        "echo or checksum",
    )
    bank = response[19:-1]
    expected_bank = expected(mode, packet)[19:-1]
    return {
        "sequence": seq,
        "bank": bank.hex(),
        "command": packet.hex(),
        "reply": response.hex(),
        "mismatches": [
            address
            for address, x, y in zip(READS, bank, expected_bank, strict=True)
            if x != y
        ],
        "hardware_verified": False,
        "timing_evidence": False,
    }


def verify_run(mode, manifest, replies):
    require(
        type(manifest) in (list, tuple)
        and type(replies) in (list, tuple)
        and 0 < len(manifest) == len(replies) <= 65536,
        "frame count",
    )
    seen = set()
    observations = []
    for req, reply in zip(manifest, replies, strict=True):
        obs = inspect(mode, req, reply)
        require(obs["sequence"] not in seen, "sequence reused")
        require(not obs["mismatches"], "unexpected bank")
        seen.add(obs["sequence"])
        observations.append(obs)
    return observations


def matched(mode):
    for i, t in enumerate(trials()):
        a, q = t.operands()
        frame = request(mode, i, a, q, q, t.carry, t.setting())
        require(
            bus(mode, frame) == t.writes()
            and expected(mode, frame)[19:-1] == t.expected(),
            "common input changed",
        )
        yield frame


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("layout", choices=tuple(LAYOUTS))
    ap.add_argument("--trial", type=int, default=261)
    ap.add_argument("--reply", type=bytes.fromhex)
    opt = ap.parse_args()
    if not 0 <= opt.trial < 792:
        ap.error("trial must be 0..791")
    p = list(matched(opt.layout))[opt.trial]
    result = {
        "mode": opt.layout,
        "trial": opt.trial,
        "request": p.hex(),
        "expected": expected(opt.layout, p).hex(),
        "bus": bus(opt.layout, p).hex(),
        "hardware_verified": False,
    }
    if opt.reply is not None:
        result["unverified_frame"] = inspect(opt.layout, p, opt.reply)
    print(json.dumps(result, sort_keys=True))
