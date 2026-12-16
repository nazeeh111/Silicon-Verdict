"""Four-way prototype protocol. All packet and response functions are pure."""

import argparse
import json

POSITIONS = {"four": (0, 1, 1, 0, 2, 3, 3, 2), "exchange4": (1, 0, 0, 1, 3, 2, 2, 3)}
LAYOUT = {"four": 196, "exchange4": 197}
STIMULI = ((61, 0), (205, 2), (77, 114))


def check(ok, err):
    if not ok:
        raise ValueError(err)


def protect(data):
    """Append CRC-8/SMBUS, no reflection, zero initial remainder."""
    bits = int.from_bytes(data, "big") << 8
    while bits.bit_length() > 8:
        bits ^= 0x107 << (bits.bit_length() - 9)
    return data + bytes([bits])


def packet(mode, tag, a, q, edges=2, mask=15, slot=255, value=0):
    check(mode in LAYOUT, "unknown assignment")
    check(
        all(
            type(x) is int and 0 <= x <= 255
            for x in (tag, a, q, edges, mask, slot, value)
        ),
        "expected unsigned byte fields",
    )
    check(
        edges < 4 and mask < 16 and (slot < 15 or (slot == 255 and value == 0)),
        "invalid command",
    )
    return protect(
        bytes([231, tag, edges, mask, slot, value, LAYOUT[mode], 201, q, a, 90])
    )


def decode(mode, tx):
    check(isinstance(tx, bytes) and len(tx) == 12, "request length")
    _, tag, edges, mask, slot, value, _, _, q, a, _, _ = tx
    check(
        tx == packet(mode, tag, a, q, edges, mask, slot, value),
        "bad assignment, framing or CRC",
    )
    return a, q, edges, mask, slot, value


def before(mode, tx):
    _a, q, _count, _mask, slot, value = decode(mode, tx)
    state = [q] * 15 + [160]
    if slot != 255:
        state[slot] = value
    return state


def step(mode, fields, a, mask):
    previous = fields
    updated = fields.copy()
    updated[0] = a
    updated[1] ^= a
    updated[14] ^= a
    updated[2] = ((previous[2] << 1) & 255) | (1 ^ (previous[2] >> 7))
    updated[3] = (previous[3] >> 1) | ((1 ^ (previous[3] & 1)) << 7)
    updated[4] ^= 255
    updated[5] = 255 - a
    for lane, method in enumerate(POSITIONS[mode], 6):
        if mask & (1 << method):
            updated[lane] = (21 * a + 25 * previous[lane]) % 256
    updated[15] = 160 + min(7, 2 * (previous[15] & 7) + 1)
    return updated


def reply(mode, tx):
    a, _, count, mask, _, _ = decode(mode, tx)
    state = before(mode, tx)
    for _ in range(count):
        state = step(mode, state, a, mask)
    return protect(bytes([126]) + tx[1:11] + bytes(state))


def verify(mode, tx, rx):
    _a, _q, _n, _mask, _slot, _value = decode(mode, tx)
    check(type(rx) is bytes and len(rx) == 28, "reply length")
    check(
        protect(rx[:-1]) == rx and rx[0] == 126 and rx[1:11] == tx[1:11],
        "reply CRC or echo",
    )
    check(not rx[26] & 8, "duplicate read error")
    check(rx == reply(mode, tx), "wrong captured byte, edge count or monitor")
    return list(rx[11:27])


def requests(mode):
    out = []

    def issue(a, q, n=2, mask=15, slot=255, value=0):
        out.append(packet(mode, len(out), a, q, n, mask, slot, value))

    for a, q in STIMULI:
        for n in range(4):
            issue(a, q, n)
    for mask in range(16):
        issue(205, 2, 2, mask)
    for i in range(15):
        issue(77, 114, 2, 15, i, 90 + i)
    for t in (0, 1, 3):
        for a, b in ((0, 0), (255, 255), (85, 170)):
            issue(a, b, t)
    check(len(out) == len(set(out)) == 52, "incomplete corpus")
    return out


def records(mode):
    return [
        {
            "layout": mode,
            "request": r.hex(),
            "reply": reply(mode, r).hex(),
            "evidence": "fpga_simulation",
        }
        for r in requests(mode)
    ]


def commands(mode, tx):
    """Command/data pairs for an external stopped-clock controller. No I/O."""
    a, q, pulses, mask, slot, value = decode(mode, tx)
    writes = [(31, q)]
    if slot != 255:
        writes.append((16 + slot, value))
    return writes + [(48, a)] + [(32 + mask, a)] * pulses


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=POSITIONS)
    p.add_argument("--sample", choices=range(52), type=int, default=6)
    args = p.parse_args()
    req = requests(args.mode)[args.sample]
    print(
        json.dumps(
            {
                "evidence": "offline_oracle",
                "physical": False,
                "layout": args.mode,
                "request": req.hex(),
                "expected": reply(args.mode, req).hex(),
                "bytes": verify(args.mode, req, reply(args.mode, req)),
                "command_data": commands(args.mode, req),
            },
            indent=2,
        )
    )
