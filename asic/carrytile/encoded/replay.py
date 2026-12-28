"""Independent, standard-library replay of version F pin logs.

This reader takes no code, patterns or expected answers from the simulator.
It reconstructs requests from the public sampling rule and the frozen E table.
"""

import argparse
import csv
import hashlib
import json
import struct
import zlib
from collections import Counter
from itertools import product
from pathlib import Path

BASE = Path(__file__).resolve().parent
TABLE = BASE.parent / "bypass/records/directions/classes.csv"
RECORDS = BASE / "records/pins"
TABLE_SHA = "828c137e56e43c62608edc5ca77bda1f520b146a828514e9632618b515fc7d07"
SEED = "0b5a2cdcdefaf2091de4757a721ff2bd396f83d6"
ORDERS = ("carrytile", "carryfliptile")
WIDTHS = (0, 8, 32)
CORNERS = ("ff", "tt", "ss")
ACTIONS = ("arithmetic", "bypass", "arithmetic_held", "bypass_held")
SIZE = 1816
MASK = (1 << 32) - 1


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def indices(path=TABLE):
    raw = path.read_bytes()
    check(sha(raw) == TABLE_SHA, "wrong endpoint table")
    result = {}
    for row in csv.DictReader(raw.decode("ascii").splitlines()):
        name, match = row["layout"].split("-")
        if match != "matched":
            continue
        c, k = int(row["carry"]), int(row["k"])
        key = name, row["corner"], c, k
        pair = int(row["bit0"]), int(row["bit1"])
        check(
            key not in result and all(0 <= bit <= min(k, 31) for bit in pair),
            "invalid endpoint",
        )
        result[key] = pair
    check(set(result) == set(product(ORDERS, CORNERS, range(2), range(33))), "classes")
    return result


def corpus():
    for i in range(256):
        seed = f"sv-encoded-v1/{SEED}/{i}".encode("ascii")
        a, q, c = struct.unpack_from(">IIB", hashlib.sha256(seed).digest())
        yield "reference", "tt", a, q, c & 1
    for corner, c, k in product(CORNERS, range(2), range(33)):
        q = ((1 << k) - c) & MASK
        yield "challenge", corner, q ^ ((1 << k) - 1), q, c


def stream(path, n):
    # Bound both the compressed and expanded forms. Reject appended members.
    check(0 < path.stat().st_size <= 2 * n, "file length")
    data = zlib.decompressobj()
    body = data.decompress(path.read_bytes(), n + 1)
    check(len(body) == n and data.eof and not data.unused_data, "stream envelope")
    return body


def capture(directory, phase, mode, width):
    size = 108 if phase == "rtl" else 324
    raw = stream(directory / (phase + ".bin.z"), SIZE * size)
    content = (directory / (phase + ".json")).read_bytes()
    record = json.loads(content)
    check(
        (json.dumps(record, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
        == content,
        "duplicate or noncanonical fields",
    )
    expected = {
        "schema": "sv-encoded-pins-1",
        "phase": phase,
        "mode": mode,
        "width": width,
        "evidence": "functional_verilog",
        "registration": SEED,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "clocks": 20 * SIZE,
        "shots": SIZE,
        "injections": 2 * SIZE if phase == "mapped" else 0,
        "bytes": len(raw),
        "raw": sha(raw),
    }
    for key, value in expected.items():
        actual = record.get(key)
        check(
            type(actual) is type(value) and actual == value, phase + " receipt " + key
        )
    return raw, record


def banks(record, count, label):
    check(len(record) == count * 54, "truncated " + label)
    blocks = []
    for i in range(0, len(record), 54):
        row = record[i : i + 27]
        check(row == record[i + 27 : i + 54][::-1], "scan direction " + label)
        blocks.append(row)
    return blocks


def program(a, raw, carry, setting, bits):
    # Top two bits encode reset released and rising edge, in that order.
    edges = [0x10000] * 3
    for base, word in zip((0x94, 0x80, 0x84), (a, *raw), strict=True):
        for j in range(4):
            edges.append(0x30000 + ((base + j) << 8) + ((word >> (8 * j)) & 255))
    edges.extend([0x39800 + carry, 0x3C000 + setting, 0x3C000 + setting])
    scan = [0x20000 + (j << 8) for j in range(27)]
    read = scan + scan[::-1]
    pattern = edges + read + [0x3C1AD] * 2 + read
    return (
        f"{bits[0]} {bits[1]}\n" + "".join(f"{item:05x}\n" for item in pattern)
    ).encode()


def verify_shot(rows, a, q, c, bits, width, action, label):
    before, after, injected0, released0, injected1, released1 = rows
    data = struct.unpack("<II8xI7B", before)
    raw, setting = data[:2], data[4]
    check(
        before[8:16] == bytes(8)
        and data[2] == a
        and data[3] == 0xA4 + c
        and data[5:] == (0, 0, 0, 0, 0xF1),
        "armed bank " + label,
    )
    held, bypass = divmod(action, 2)
    check(setting & 0xC3 == 3 + 64 * held + 128 * bypass, "branch " + label)
    check(released0 == released1 == after, "release " + label)
    carry = c if held else 1 - c
    check(
        after[8:20] == before[8:20]
        and after[20:]
        == bytes(
            (0xA4 + 2 * c + carry, setting, carry * 255, carry * 255, 0xAD, 0, 0xF4)
        ),
        "status " + label,
    )
    seen = []
    for lane, (bit, forced) in enumerate(
        zip(bits, (injected0, injected1), strict=True)
    ):
        old = raw[lane]
        flip = not (setting & (4 << lane))
        check(old ^ (((1 << width) - 1) if flip else 0) == q, "decode " + label)
        start = ((a + q + c) >> bit) & 1
        check(flip == (bit < width and ((q >> bit) & 1) != start), "choice " + label)
        polarity = (setting >> (4 + lane)) & 1
        check(polarity ^ c == start, "bypass polarity " + label)
        result = (carry ^ polarity) * MASK if bypass else (a + q + carry) & MASK
        check(struct.unpack_from("<I", after, 4 * lane)[0] == result, "result " + label)
        diff = int.from_bytes(forced, "little") ^ int.from_bytes(after, "little")
        expect = ((result ^ old) & (1 << bit)) << (32 * lane)
        check(diff == expect, "retained position " + label)
        seen.append(bool(diff))
    return tuple(seen), program(a, raw, c, setting, bits)


def verify(mode, width, targets, directory=RECORDS, compare=None):
    label = mode + "-" + str(width)
    folder = directory / label
    rtl, r = capture(folder, "rtl", mode, width)
    mapped, m = capture(folder, "mapped", mode, width)
    check(r["baseline"] == m["baseline"] == sha(rtl), "baseline identity")
    check(r["observations"] == {}, "unrequested fault counts")
    if compare is not None:
        for phase, body, record in (("rtl", rtl, r), ("mapped", mapped, m)):
            second, new = capture(compare / label, phase, mode, width)
            check(body == second, label + " replay bytes")
            # Ignore only tool version strings and the choice of deflater.
            check(
                {k: v for k, v in record.items() if k != "tools"}
                == {k: v for k, v in new.items() if k != "tools"},
                label + " replay receipt",
            )
    counts = Counter()
    requests = hashlib.sha256()
    step = 0
    for group, corner, a, q, c in corpus():
        # Directly locate the high changed bit by evaluating both sums.
        changed = ((a + q) ^ (a + q + 1)) & MASK
        k = 32 if a ^ q == MASK else changed.bit_length() - 1
        bits = targets[mode, corner, c, k]
        active = []
        for j, arm in enumerate(ACTIONS):
            context = label + " shot " + str(step)
            chunk = mapped[324 * step : 324 * (step + 1)]
            check(
                chunk[:108] == rtl[108 * step : 108 * (step + 1)],
                "RTL mismatch " + context,
            )
            observed, commands = verify_shot(
                banks(chunk, 6, context), a, q, c, bits, width, j, context
            )
            requests.update(commands)
            active.append(observed)
            name = f"{group}/{corner}/{arm}/"
            counts[name + "tested"] += 1
            counts[name + "detected"] += sum(observed)
            counts[name + "both"] += int(all(observed))
            step += 1
        check(
            active[0] == active[1]
            and active[2] == active[3]
            and active[2] == tuple(not x for x in active[0]),
            "held controls",
        )
    check(step == SIZE and dict(counts) == m["observations"], label + " event counts")
    check(
        requests.hexdigest()
        == m["inputs"]["commands.txt"]
        == r["inputs"]["commands.txt"],
        label + " request identity",
    )
    return counts


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--compare", type=Path, help="fresh output directory from pins --out"
    )
    args = cli.parse_args()
    targets = indices()
    detected = 0
    for mode, width in product(ORDERS, WIDTHS):
        counts = verify(mode, width, targets, compare=args.compare)
        detected += sum(v for k, v in counts.items() if k.endswith("/detected"))
        print(
            mode,
            width,
            "reference",
            counts["reference/tt/arithmetic/both"],
            "of 256",
            "challenge (ff, tt, ss)",
            *[counts[f"challenge/{p}/arithmetic/both"] for p in CORNERS],
            "of 66",
        )
    check(
        detected == 6 * SIZE,
        "equal number of hidden and visible forced writes over the balanced controls",
    )
    print(
        "Checked",
        6 * SIZE,
        "transactions per tier,",
        12 * SIZE,
        "injections,",
        detected,
        "changed scans across active and held arms. Functional simulation only.",
    )


if __name__ == "__main__":
    main()
