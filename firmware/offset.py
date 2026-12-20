"""Build and verify passive frames for the iCEBreaker offset experiment.

This module performs no device I/O. Even a perfect response is only a
functional check of the FPGA alias of the delayed-data instrument.
"""

import argparse
import json

LAYOUTS = {"offsetwide": 0xE4, "offsetswapwide": 0xE5}
ORDERS = {
    "offsetwide": (0, 1, 1, 0, 2, 3, 3, 2),
    "offsetswapwide": (1, 0, 0, 1, 3, 2, 2, 3),
}


def require(value, why):
    if not value:
        raise ValueError(why)


def crc8(message):
    # Polynomial long division, independent of the shift loop in the RTL.
    require(type(message) is bytes and len(message) <= 22, "packet body")
    current = int.from_bytes(message, "big") << 8
    while current.bit_length() > 8:
        current ^= 0x107 << (current.bit_length() - 9)
    return current


def protect(payload):
    return payload + bytes([crc8(payload)])


def request(mode, sequence, a, q, setting=15):
    require(type(mode) is str and mode in LAYOUTS, "unknown assignment")
    require(
        all(type(v) is int and 0 <= v <= 255 for v in [sequence, a, q, setting]),
        "non-byte command",
    )
    return protect(bytes([0xA5, LAYOUTS[mode], sequence, a, q, setting]))


def parse(mode, packet):
    require(
        mode in LAYOUTS and type(packet) is bytes and len(packet) == 7, "request length"
    )
    require(packet == request(mode, *packet[2:6]), "request identity or CRC")
    return tuple(packet[2:6])


def expected(mode, packet):
    sequence, a, q, setting = parse(mode, packet)
    new = a if setting & 64 else a ^ 1
    broadcast = 255 * (new & 1)
    result = broadcast if setting & 128 else (21 * new + 25 * q) % 256
    lanes = [result if (setting >> k) & 1 else q for k in ORDERS[mode]]
    controls = [broadcast, broadcast, new, a, setting, 2, sequence ^ 0xC1, 0xB4]
    return protect(bytes([0x5A, *packet[1:6], *lanes, *controls]))


def verify(mode, packet, reply):
    sequence, _, _, _ = parse(mode, packet)
    require(type(reply) is bytes and len(reply) == 23, "response length")
    require(reply[-1] == crc8(reply[:-1]), "response CRC")
    require(reply[:6] == bytes([0x5A, *packet[1:6]]), "wrong design or stale command")
    wanted = expected(mode, packet)
    for address, (got, want) in enumerate(zip(reply[6:22], wanted[6:22], strict=True)):
        require(
            got == want,
            f"register {address:x} mismatch, expected {want:02x} read {got:02x}",
        )
    return {
        "sequence": sequence,
        "layout": mode,
        "q": list(reply[6:14]),
        "taps": list(reply[14:16]),
        "status": reply[21],
        "verified": "functional_bytes",
        "device_identity_verified": False,
        "timing_evidence": False,
    }


def verify_run(mode, manifest, replies):
    require(
        type(manifest) in (list, tuple)
        and 1 <= len(manifest) <= 256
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
    cli.add_argument("--a", type=int, default=204)
    cli.add_argument("--q", type=int, default=2)
    cli.add_argument("--setting", type=lambda s: int(s, 0), default=15)
    cli.add_argument("--sequence", type=int, default=1)
    cli.add_argument(
        "--reply", type=bytes.fromhex, help="verify a previously captured frame"
    )
    args = cli.parse_args()
    frame = request(args.mode, args.sequence, args.a, args.q, args.setting)
    print("request", frame.hex())
    print("predicted", expected(args.mode, frame).hex())
    if args.reply is not None:
        print(json.dumps(verify(args.mode, frame, args.reply), sort_keys=True))
