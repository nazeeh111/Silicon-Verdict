"""Offline F request and reply codec. No port access or interpretation as measurements."""

from itertools import product

from asic.carrytile.encoded.design import MODES, WIDTHS, WORD
from firmware import tile_link
from firmware.carryspan import protect, require

CONFIGS = {f"{m}-{w}": (m, w) for m, w in product(MODES, WIDTHS)}
LAYOUTS = {k: 0xF8 + i for i, k in enumerate(CONFIGS)}
READS = tile_link.READS


def decode(mode):
    require(type(mode) is str and mode in CONFIGS, "unknown F configuration")
    return CONFIGS[mode]


def request(mode, seq, a, q0, q1, carry, control, token=0xAD, *, private=True):
    base, _ = decode(mode)
    raw = tile_link.request(
        base, seq, a, q0, q1, carry, control, token, private=private
    )
    return protect(raw[:1] + bytes([LAYOUTS[mode]]) + raw[2:-1])


def original(mode, raw):
    base, _ = decode(mode)
    require(
        type(raw) is bytes
        and len(raw) == 20
        and raw[1] == LAYOUTS[mode]
        and protect(raw[:-1]) == raw,
        "request length, F identifier or CRC",
    )
    return protect(raw[:1] + bytes([tile_link.LAYOUTS[base]]) + raw[2:-1])


def parse(mode, raw):
    return tile_link.parse(decode(mode)[0], original(mode, raw))


def bus(mode, raw):
    return tile_link.bus(decode(mode)[0], original(mode, raw))


def expected(mode, raw):
    base, width = decode(mode)
    _, a, q0, q1, c, setting, token, _ = parse(mode, raw)
    advance = c ^ int((setting & 64) == 0)
    result = []
    for i, stored in enumerate((q0, q1)):
        enable = 1 << (i ^ int(base == MODES[1]))
        if not setting & enable:
            out = stored
        elif setting & 128:
            out = WORD * (advance ^ ((setting >> (4 + i)) & 1))
        else:
            low = 0 if setting & (4 << i) else (1 << width) - 1
            out = (a + (stored ^ low) + advance) & WORD
        result.append(out)
    body = tile_link.BANK.pack(
        *result,
        a,
        0xA4 + 2 * c + advance,
        setting,
        255 * advance,
        255 * advance,
        token,
        2,
        0xF4,
    )
    return protect(b"\x5a" + raw[1:-1] + body)


def inspect(mode, command, reply):
    ideal = expected(mode, command)
    require(
        type(reply) is bytes
        and len(reply) == 39
        and reply[:19] == ideal[:19]
        and protect(reply[:-1]) == reply,
        "length, echoed request or reply CRC",
    )
    return [
        i for i, x, y in zip(READS, reply[19:-1], ideal[19:-1], strict=True) if x != y
    ]


def verify_run(mode, commands, replies):
    require(0 < len(commands) == len(replies) <= 65536, "frame count")
    seen = set()
    for tx, rx in zip(commands, replies, strict=True):
        require(not inspect(mode, tx, rx), "unexpected result bank")
        seq = int.from_bytes(tx[2:4], "little")
        require(seq not in seen, "duplicate frame")
        seen.add(seq)
