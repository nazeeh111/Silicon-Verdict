"""Version E wire format. All routines are pure and require an exact image ID."""

from firmware import tile_link as legacy
from firmware.carryspan import protect, require
from firmware.carrytile import MASK, READS, TOKEN

LAYOUTS = {
    "carrytile-tagged": 0xE8,
    "carrytile-matched": 0xE9,
    "carryfliptile-tagged": 0xEA,
    "carryfliptile-matched": 0xEB,
}


def order(mode):
    require(type(mode) is str and mode in LAYOUTS, "unknown E image")
    return mode.split("-")[0]


def retag(data, ident):
    return protect(data[:1] + bytes([ident]) + data[2:-1])


def request(mode, seq, a, q0, q1, c, setting, token=TOKEN, *, private=False):
    base = order(mode)
    original = legacy.request(base, seq, a, q0, q1, c, setting, token, private=private)
    return retag(original, LAYOUTS[mode])


def original(mode, packet):
    """Check the wire form before translating for the shared bus planner."""
    base = order(mode)
    require(
        type(packet) is bytes
        and len(packet) == 20
        and packet[1] == LAYOUTS[mode]
        and protect(packet[:-1]) == packet,
        "request length, layout or CRC",
    )
    return retag(packet, legacy.LAYOUTS[base])


def parse(mode, packet):
    return legacy.parse(order(mode), original(mode, packet))


def bus(mode, packet):
    return legacy.bus(order(mode), original(mode, packet))


def expected(mode, packet):
    _, a, q0, q1, c, setting, token, _ = parse(mode, packet)
    target = c ^ int(not setting & 64)
    result = []
    for lane, word in enumerate((q0, q1)):
        # Enable bits follow implementations. Invert bits follow physical lanes.
        method = lane ^ int(order(mode) == "carryfliptile")
        if setting & (1 << method):
            if setting & 128:
                invert = (setting >> (lane + 4)) & 1 if mode.endswith("-matched") else 0
                word = MASK * (target ^ invert)
            else:
                word = (word + a + target) & MASK
        result.append(word)
    body = legacy.BANK.pack(
        *result,
        a,
        164 + 2 * c + target,
        setting,
        255 * target,
        255 * target,
        token,
        2,
        0xE4,
    )
    return protect(b"\x5a" + packet[1:-1] + body)


def inspect(mode, packet, reply):
    ideal = expected(mode, packet)
    require(
        type(reply) is bytes
        and len(reply) == len(ideal)
        and reply[:19] == ideal[:19]
        and protect(reply[:-1]) == reply,
        "reply length, echo or CRC",
    )
    return {
        "sequence": int.from_bytes(packet[2:4], "little"),
        "mismatches": [
            addr
            for addr, got, want in zip(READS, reply[19:-1], ideal[19:-1], strict=True)
            if got != want
        ],
    }


def verify_run(mode, commands, replies):
    require(0 < len(commands) == len(replies) <= 65536, "frame count")
    seen = set()
    for command, reply in zip(commands, replies, strict=True):
        item = inspect(mode, command, reply)
        require(item["sequence"] not in seen, "duplicate sequence")
        require(not item["mismatches"], "register mismatch")
        seen.add(item["sequence"])
