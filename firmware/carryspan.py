"""Passive 32-bit register protocol for the carryspan FPGA functional model.

No port is opened. The predicted reply cannot certify a device or timing.
"""

import argparse
import json
import struct

LAYOUTS = {"carryspan": 0xE6, "carryflipspan": 0xE7}
ORDERS = {"carryspan": (0, 1, 2, 3), "carryflipspan": (3, 2, 1, 0)}
MASK = 0xFFFFFFFF
COMMAND = struct.Struct("<BBH5IBB")
BANK = struct.Struct("<5I7B")


def require(value, why):
    if not value:
        raise ValueError(why)


def crc8(message):
    # Polynomial long division, independent of the shift loop in the RTL.
    require(type(message) is bytes and len(message) <= 53, "packet body")
    current = int.from_bytes(message, "big") << 8
    while current.bit_length() > 8:
        current ^= 0x107 << (current.bit_length() - 9)
    return current


def protect(payload):
    return payload + bytes([crc8(payload)])


def request(mode, sequence, a, q, carry, setting=15):
    require(type(mode) is str and mode in LAYOUTS, "unknown layout")
    require(type(q) in (list, tuple) and len(q) == 4, "four Q words required")
    for key, v, limit in [
        ("sequence", sequence, 65535),
        ("carry", carry, 1),
        ("setting", setting, 255),
        *(("operand", u, MASK) for u in [a, *q]),
    ]:
        require(type(v) is int and 0 <= v <= limit, "invalid " + key)
    return protect(COMMAND.pack(0xA5, LAYOUTS[mode], sequence, a, *q, carry, setting))


def parse(mode, packet):
    require(type(packet) is bytes and len(packet) == 27, "request length")
    _, _, seq, a, *q, carry, setting = COMMAND.unpack(packet[:-1])
    require(
        request(mode, seq, a, q, carry, setting) == packet,
        "request layout, header or CRC",
    )
    return seq, a, q, carry, setting


def expected(mode, packet):
    sequence, a, q, carry, setting = parse(mode, packet)
    now = carry if setting & 64 else carry ^ 1
    words = []
    for method, old in zip(ORDERS[mode], q, strict=True):
        candidate = MASK * now if setting & 128 else (a + old + now) & MASK
        words.append(candidate if setting & (1 << method) else old)
    bank = BANK.pack(
        *words,
        a,
        0xA4 | (carry << 1) | now,
        setting,
        255 * now,
        255 * now,
        (sequence & 255) ^ 0xC1,
        2,
        0xD4,
    )
    return protect(b"\x5a" + packet[1:-1] + bank)


def verify(mode, packet, reply):
    sequence, _, _, _, _ = parse(mode, packet)
    require(type(reply) is bytes and len(reply) == 54, "response length")
    require(reply[-1] == crc8(reply[:-1]), "response CRC")
    require(reply[:26] == b"\x5a" + packet[1:-1], "stale or unrelated request")
    wanted = expected(mode, packet)
    for j, (observed, target) in enumerate(
        zip(reply[26:53], wanted[26:53], strict=True)
    ):
        require(
            observed == target,
            f"register {j:02x} expected {target:02x} read {observed:02x}",
        )
    return {
        "sequence": sequence,
        "layout": mode,
        "q": list(BANK.unpack(reply[26:53])[:4]),
        "taps": list(reply[48:50]),
        "status": reply[52],
        "verified": "functional_bytes",
        "device_identity_verified": False,
        "timing_evidence": False,
    }


def verify_run(mode, manifest, replies):
    require(
        type(manifest) in (list, tuple)
        and 1 <= len(manifest) <= 65536
        and type(replies) in (list, tuple)
        and len(replies) == len(manifest),
        "missing or extra frame",
    )
    require(
        len({parse(mode, v)[0] for v in manifest}) == len(manifest),
        "duplicate sequence",
    )
    return [verify(mode, p, r) for p, r in zip(manifest, replies, strict=True)]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=tuple(LAYOUTS))

    def number(s):
        return int(s, 0)

    cli.add_argument("--a", type=number, default=0)
    cli.add_argument("--q", type=number, nargs=4, default=[0x7FFFFFFF] * 4)
    cli.add_argument("--carry", type=number, default=0)
    cli.add_argument("--setting", type=number, default=15)
    cli.add_argument("--sequence", type=number, default=108)
    cli.add_argument("--reply", type=bytes.fromhex, help="verify a captured hex frame")
    args = cli.parse_args()
    frame = request(args.mode, args.sequence, args.a, args.q, args.carry, args.setting)
    print("request", frame.hex())
    print("predicted", expected(args.mode, frame).hex())
    if args.reply is not None:
        print(json.dumps(verify(args.mode, frame, args.reply), sort_keys=True))
