"""Decode the 14,256 relocated scan transactions using only Python's standard library.

This reader never imports the driver, a simulation transcript, the original
answer stream or the optimization engine. It reads only the two frozen operand
tables and the file under test.
"""

import argparse
import hashlib
import json
from pathlib import Path

BENCH = Path(__file__).resolve().parents[4] / "bench/carrytile"
ORDERS = ("original", "coupled", "applied")
NAMES = (
    "carrytile",
    "carryfliptile",
    "carryrace",
    "carryfliprace",
    "carrybase",
    "carryflipbase",
)
ADDRESSES = (420, 484, 544, 608, 672, 736)


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def tables():
    first = (BENCH / "preload/results.json").read_bytes()
    second = (BENCH / "targets/inputs.json").read_bytes()
    check(
        hashlib.sha256(first).hexdigest()
        == "74654899cf96f01340c06454dbaa7e419aac8cf63d4c0655ef4986b6a94606a7",
        "prior input table",
    )
    check(
        hashlib.sha256(second).hexdigest()
        == "c8bf50e17958ce31989892226ce203ab05dcc55253e70c5c492dab34ea56d378",
        "modular input table",
    )
    old, window = json.loads(first)["rows"], json.loads(second)
    check(len(old) == 99 and len(window["rows"]) == 198, "input coverage")
    all_words = []
    for policy in ORDERS:
        for case in range(792):
            active = case // 4 * 4 + 1
            if policy != "applied":
                pair = old[case // 8]["policies"][policy]
            elif active in (253, 261):
                # The unique common-A example was specified separately from the per-row solutions.
                pair = {
                    "a": 0xE10F0F0F,
                    "q": 0x9EF0F0F0 if active == 253 else 0x1EF0F0F0,
                }
            else:
                pair = window["rows"][str(active)]["rules"]["modular"]["protected"]
            a, q = pair["a"], pair["q"]
            check(0 <= a < 2**32 and 0 <= q < 2**32, "operand range")
            all_words.append((policy, case, a, q))
    return all_words


def addition(a, b, carry):
    """Bitwise full adder with the final carry discarded."""
    out = 0
    for j in range(32):
        x, y = (a >> j) & 1, (b >> j) & 1
        out |= (x ^ y ^ carry) << j
        carry = (x & y) | (carry & (x | y))
    return out


def decode(raw, case, a, q):
    check(len(raw) == 108, "truncated transaction")
    first, second = raw[:27], raw[54:81]
    check(first[::-1] == raw[27:54] and second[::-1] == raw[81:], "address order")
    start, control = divmod(case % 8, 4)
    bypass, change = divmod(control, 2)
    final = start ^ change
    setting = (0x4F, 0x0F, 0xCF, 0x8F)[control]
    answer = final * 0xFFFFFFFF if bypass else addition(a, q, final)
    for post, bank in enumerate((first, second)):
        word = answer if post else q
        for lane in range(2):
            check(
                int.from_bytes(bank[4 * lane : 4 * lane + 4], "little") == word,
                "result word",
            )
        check(bank[8:16] == bytes(8), "inactive lane bytes")
        check(int.from_bytes(bank[16:20], "little") == a, "operand A")
        tag = 0xA4 + (start * 2 + final if post else start)
        check(bank[20] == tag and bank[21] == setting, "controller state")
        check(bank[22:24] == bytes([255 * final * post]) * 2, "carry replica")
        check(
            bank[24] == (0xAD if post else 0) and bank[25] == 0, "echo or pulse count"
        )
        check(bank[26] == (0xD4 if post else 0xD1), "status")


def validate(raw):
    check(type(raw) is bytes and len(raw) == 1539648, "panel size")
    trial = tables()
    total = 0
    for address in ADDRESSES:
        for policy, case, a, q in trial:
            try:
                decode(raw[total : total + 108], case, a, q)
            except ValueError as error:
                raise ValueError(
                    f"address {address} {policy} case {case}, byte offset {total}, {error}"
                ) from error
            total += 108
    check(total == len(raw), "trailing data")
    return {
        "layouts": len(ADDRESSES),
        "transactions": total // 108,
        "scans": total // 27,
        "bytes": total,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    result = validate(parser.parse_args().path.read_bytes())
    print(json.dumps(result, sort_keys=True))
