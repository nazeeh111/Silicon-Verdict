"""Issue the same 48 stopped trials to every address in the fixed panel."""

import hashlib
from itertools import product

from manufacturing.records import digest, require

# The command reference orders method bits as Direct, Neural, Skip8, Stagger.
# Read order is the byte address order for that physical implementation.
LANES = (
    (0, 1),
    (1, 0),
    (1, 2),
    (2, 1),
    (0, 2),
    (2, 0),
    (0, 1, 1, 0, 2, 3, 3, 2),
    (1, 0, 0, 1, 3, 2, 2, 3),
)
SETTINGS = tuple(product((0, 1, 2, 4, 8, 15), range(2), range(2), range(2)))
FULL = (1 << 32) - 1
OPEN, WRITE, GUARD, PAIR, READ, CLOSE = range(6)


def word(v):
    return v.to_bytes(4, "little")


def payload(i):
    h = hashlib.sha256(f"sv/27a/560/{i}".encode()).digest()
    a = int.from_bytes(h[:4], "little")
    # Include carry propagation to bit 31 for each enable pattern.
    q = (
        (a ^ ((1 << 31) - 1 if i % 8 == 2 else FULL))
        if i % 8 in (0, 2, 4, 6)
        else int.from_bytes(h[4:8], "little")
    )
    return a, q, h[8] or 1, h[9]


def trial(i, lanes):
    mask, old, suppress, bypass = SETTINGS[i]
    base = 16 if len(lanes) == 2 else 32
    a, q, delta, token = payload(i)
    private = (13 * i + 1) % (4 * len(lanes))
    setting = mask | (((i // 4 + i) % 4) << 4) | (suppress << 6) | (bypass << 7)
    data = bytearray(word(q) * len(lanes))
    data[private] ^= delta
    stream = []

    def write(cmd, v, rst=1):
        stream.append((WRITE, rst, cmd, v, 0))

    def guard(value):
        stream.append((GUARD, 1, base + 10, 0, value))

    stream.append((OPEN, 0, 0, 0, 0))
    write(0, 0, rst=0)
    for j, v in enumerate(word(q)):
        write(128 + base + j, v)
    write(128 + private, data[private])
    for j, v in enumerate(word(a)):
        write(132 + base + j, v)
    write(136 + base, old)
    guard(208)
    write(192, setting)
    guard(209)
    stream.append((PAIR, 1, 193, token, 0))
    guard(212)
    new = old ^ (1 - suppress)
    reply = bytearray(base)
    for j, role in enumerate(lanes):
        k = 4 * j
        value = int.from_bytes(data[k : k + 4], "little")
        if mask & (1 << role):
            value = new * FULL if bypass else (a + value + new) & FULL
        reply[k : k + 4] = word(value)
    reply.extend(word(a))
    reply.extend((164 | old << 1 | new, setting, new * 255, new * 255, token, 0, 212))
    for _ in range(2):
        for j, v in enumerate(reply):
            stream.append((READ, 1, j, 0, v))
    stream.append((CLOSE, 0, 0, 0, 0))
    return stream, bytes(reply) * 2


def generate():
    commands = []
    data = bytearray()
    for slot, lanes in enumerate(LANES):
        for i in range(48):
            stream, reply = trial(i, lanes)
            for action in stream:
                commands.append(" ".join(map(str, (slot, i, *action))) + "\n")
            data.extend(reply)
    require(
        len(commands) == 23808 + 384 * 18 and len(data) == 23808, "challenge length"
    )
    return "".join(commands).encode(), bytes(data)


if __name__ == "__main__":
    for body in generate():
        print(len(body), digest(body))
