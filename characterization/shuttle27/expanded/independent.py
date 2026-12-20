"""Standalone checker for the panel. Uses only the standard library and raw bytes."""

import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
LABELS = ("default", "neural", "skip8", "stagger")
PANELS = (
    (417, "carrytile", "01"),
    (481, "carryfliptile", "10"),
    (544, "carryrace", "12"),
    (608, "carryfliprace", "21"),
    (672, "carrybase", "02"),
    (736, "carryflipbase", "20"),
    (291, "carryjoint60", "01102332"),
    (355, "carryflipjoint60", "10013223"),
)
VECS = 48
MASKS = (0, 1, 2, 4, 8, 15)


def insist(ok, why):
    if not ok:
        raise ValueError(why)


def assemble(rows):
    """Tie lane orders and addresses to the earlier design records."""
    design_root = BASE.parents[2] / "asic"
    insist(len(rows) == 8, "eight blocks required")
    for (addr, label, order), r in zip(PANELS, rows, strict=True):
        large = len(order) == 8
        here = design_root / ("carryjoint" if large else "carrytile")
        old = json.loads((here / "records" / (label + ".json")).read_bytes())
        choices = json.loads((here / "registered.json").read_bytes())
        verilog = choices["designs" if large else "inputs"][label]["files"][
            "src/project.v"
        ]
        insist(
            r
            == {
                "address": addr,
                "name": label,
                "side": 2 if large else 1,
                "methods": [LABELS[int(z)] for z in order],
                "netlist": old["net_sha256"],
                "source": verilog,
                "evidence": old["pin"]["evidence"],
            }
            and r["methods"] == old["methods"]
            and old["decision"] == "HOLD"
            and old["physical"] is False
            and old["approved_for_submission"] is False,
            "identity " + label,
        )


def load(i, n):
    raw = hashlib.sha256(b"sv/27a/560/%d" % i).digest()
    a = int.from_bytes(raw[:4], "little")
    if i & 1:
        initial = raw[4:8]
    else:
        initial = bytes(255 - v for v in raw[:4])
        if i % 8 == 2:
            initial = initial[:3] + bytes([initial[3] ^ 128])
    words = list(initial) * n
    words[(1 + 13 * i) % (4 * n)] ^= raw[8] if raw[8] else 1
    return a, words, raw[9]


def plus(a, b, carry):
    # Form successive bits and ripple the carry without whole-word addition.
    result = 0
    for k in range(32):
        x = (a >> k) & 1
        y = (b >> k) & 1
        result |= (x ^ y ^ carry) << k
        carry = (x & y) | (x & carry) | (y & carry)
    return result


def replay_one(data, j, i):
    addr, name, order = PANELS[j]
    n = len(order)
    base = max(16, 4 * n)
    loc = f"selector {addr}, trial {i}"
    insist(len(data) == 2 * (base + 11), loc + " length")
    first = data[: base + 11]
    insist(first == data[base + 11 :], loc + " unstable")
    insist(not any(first[4 * n : base]), loc + " absent Q")
    a, inputs, token = load(i, n)
    check = first[base:]
    insist(int.from_bytes(check[:4], "little") == a, loc + " operand")
    mask = MASKS[i // 8]
    old = (i >> 2) & 1
    suppressed = (i >> 1) & 1
    bypass = i & 1
    updated = old if suppressed else 1 - old
    tag = (i + (i >> 2)) % 4
    invalid_settings = (check[5] & 15) != mask or (check[5] >> 4) != (
        8 * bypass + 4 * suppressed + tag
    )
    insist(not invalid_settings, loc + " settings")
    insist(check[4] == 0xA4 + 2 * old + updated, loc + " carry")
    insist(
        check[6:8] == (b"\xff\xff" if updated else bytes(2)), loc + " reference taps"
    )
    insist(check[8:] == bytes([token, 0, 0xD4]), loc + " capture, count or status")
    paths = []
    for k, c in enumerate(order):
        role = int(c)
        q = int.from_bytes(inputs[k * 4 : k * 4 + 4], "little")
        if (mask >> role) & 1:
            if bypass:
                q = 0xFFFFFFFF if updated else 0
                op = "bypass"
            else:
                q = plus(a, q, updated)
                op = "add"
        else:
            op = "hold"
        insist(
            first[4 * k : 4 * k + 4] == q.to_bytes(4, "little"),
            loc + f" {name} lane {k}",
        )
        paths.append((LABELS[role], op))
    return paths


def validate(data):
    insist(type(data) is bytes and len(data) == 23808, "panel byte count")
    report = {m: {"add": 0, "bypass": 0, "hold": 0} for m in LABELS}
    start = 0
    for j, (_, _, order) in enumerate(PANELS):
        block = 54 if len(order) == 2 else 86
        for i in range(VECS):
            for label, mode in replay_one(data[start : start + block], j, i):
                report[label][mode] += 1
            start += block
    insist(start == len(data), "trailing data")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "path",
        type=Path,
        nargs="?",
        default=BASE / "evidence" / "routed" / "observed.bin",
    )
    args = cli.parse_args()
    print(json.dumps(validate(args.path.read_bytes()), sort_keys=True, indent=2))
    print("384 double scans verified. Digital only. HOLD")
