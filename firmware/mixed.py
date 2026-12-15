"""Twelve-byte commands for the two mixed iCEBreaker images. Offline by default."""

import hashlib
import json
from pathlib import Path

ASSIGNMENTS = {"mixed": (0, 1, 1, 0, 2, 3, 3, 2), "swapped": (1, 0, 0, 1, 3, 2, 2, 3)}
LOCK = Path(__file__).resolve().parents[1] / "asic/mixed/inputs.json"
IDENTITY = "0ec018be732bd74233848ecc8919f4d2070a4a1c5fcce054d9db555a91885161"


def check(ok, why):
    if not ok:
        raise ValueError(why)


def crc(data):
    # Polynomial division by x^8+x^2+x+1, including eight appended zeroes.
    word = int.from_bytes(data, "big") << 8
    while word > 255:
        word ^= 0x107 << (word.bit_length() - 9)
    return word


def protect(body):
    return body + bytes([crc(body)])


def packet(tag, edges, active, word, mask, q, a, override=255):
    for field, limit in (
        (tag, 255),
        (edges, 3),
        (active, 15),
        (word, 65535),
        (mask, 65535),
        (q, 255),
        (a, 255),
        (override, 255),
    ):
        check(type(field) is int and 0 <= field <= limit, "out of range")
    check(override < 15 or override == 255, "read-only status")
    return protect(
        bytes([230, tag, edges, active])
        + word.to_bytes(2, "little")
        + mask.to_bytes(2, "little")
        + bytes([q, a, override])
    )


def decode(req):
    check(
        isinstance(req, bytes) and len(req) == 12 and req[0] == 230 and crc(req) == 0,
        "request framing",
    )
    _, tag, edges, active, lo, hi, ml, mh, q, a, override, _ = req
    check(
        req == packet(tag, edges, active, lo + 256 * hi, ml + 256 * mh, q, a, override),
        "noncanonical command",
    )
    return edges, active, lo, hi, ml, mh, q, a, override


def times(x, y):
    return sum(x << k for k in range(8) if y & (1 << k))


def states(mode, req):
    """Independent shift-and-add arithmetic over each lane, including the idle case."""
    check(mode in ASSIGNMENTS, "unknown assignment")
    edges, active, lo, hi, ml, mh, q, a, override = decode(req)
    buf = bytearray([lo, hi] * 4 + [q] * 4 + [ml, mh, 0, 160])
    if override != 255:
        buf[override] = 90
    result = [bytes(buf)]
    for j in range(edges):
        for i, method in enumerate(ASSIGNMENTS[mode]):
            if not active & (1 << method):
                continue
            if i < 4:
                product = times(buf[2 * i], buf[2 * i + 1])
                buf[2 * i] = (product & 255) ^ buf[12]
                buf[2 * i + 1] = (product >> 8) ^ buf[13]
            else:
                buf[i + 4] = (times(a, 37) + times(buf[i + 4], 45)) % 256
        buf[14] = ((buf[14] ^ (a | 128)) & 240) | (a & 15)
        buf[15] = 160 + ((1 << (j + 1)) - 1)
        result.append(bytes(buf))
    return result


def response(mode, req):
    return protect(bytes([110]) + req[1:-1] + states(mode, req)[-1])


def verify(mode, req, answer):
    check(
        isinstance(answer, bytes)
        and len(answer) == 28
        and answer[0] == 110
        and crc(answer) == 0,
        "reply framing",
    )
    check(answer[1:11] == req[1:-1], "wrong echo")
    check(not answer[26] & 8, "repeated read failed")
    wanted = response(mode, req)
    for i, (got, expected) in enumerate(zip(answer[11:27], wanted[11:27], strict=True)):
        check(got == expected, f"address {i} got {got:02x}, expected {expected:02x}")
    return answer[11:27]


def vectors():
    data = LOCK.read_bytes()
    check(hashlib.sha256(data).hexdigest() == IDENTITY, "design changed")
    cmd = json.loads(data)["commands"]
    all_cases = []

    def issue(sample, edges, enable, override=255):
        record = cmd[sample]
        req = packet(
            len(all_cases),
            edges,
            enable,
            record["product"][0],
            record["mask"],
            record["filter"][0],
            record["A"],
            override,
        )
        all_cases.append(req)

    for count in range(4):
        issue(0, count, 15)
    for mask in range(15):
        issue(0, 2, mask)
    for case in range(1, 9):
        issue(case, 2, 15)
    for slot in range(15):
        issue(0, 2, 15, slot)
    return all_cases


def frames(mode):
    return [
        {
            "evidence": "fpga_simulation",
            "layout": mode,
            "request": r.hex(),
            "reply": response(mode, r).hex(),
        }
        for r in vectors()
    ]


if __name__ == "__main__":
    for key in ASSIGNMENTS:
        print(key, frames(key)[2])
