"""Verify the held mapped transitions directly from the primitive tables.

Uses no HDL tools or generated comparison circuits. Checks all sample words
and all possible stored words, in separate exact bit-vector passes.
"""

import hashlib
import json
import zlib
from collections import Counter
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIZES = {"clamp": (19, 10), "complex": (20, 22), "mask": (16, 10)}


def require(value, why):
    if not value:
        raise ValueError(why)


def word(group, x):
    if group == "clamp":
        a, b = ((x >> j & 511) ^ 256 for j in (0, 9))
        arithmetic = a - b if x & (1 << 18) else a + b - 512
        if arithmetic < -256:
            return 768
        if arithmetic > 255:
            return 767
        return arithmetic % 512
    if group == "complex":
        a, b, c, d = [((x >> shift & 31) ^ 16) - 16 for shift in (0, 5, 10, 15)]
        result = complex(a, b) * complex(c, d)
        # Products and sums are small integers exactly representable in binary64.
        return int(result.real) % 2048 + 2048 * (int(result.imag) % 2048)
    index = next((k for k in range(16) if x >> k & 1), 0)
    return int(x != 0) * 512 + index * 32 + sum((x >> bit) & 1 for bit in range(16))


def reference(group):
    n, m = SIZES[group]
    size = (m + 7) // 8
    buf = bytearray()
    for x in range(1 << n):
        buf.extend(word(group, x).to_bytes(size, "little"))
    record = json.loads((HERE / "truth.json").read_bytes())[group]
    require(
        record["word_sha256"] == hashlib.sha256(buf).hexdigest(),
        "integer specification",
    )
    # Independent output order in truth.py is the port list. The wrapper
    # packs outputs in sorted port-name order, low bit first.
    perm = {
        "clamp": [9, *range(9)],
        "complex": [*range(11, 22), *range(11)],
        "mask": list(range(10)),
    }[group]
    bits = []
    for j in perm:
        trans = bytes(48 + ((i >> (j % 8)) & 1) for i in range(256))
        plane = buf[j // 8 :: size].translate(trans)
        bits.append(int(plane[::-1], 2))
    return bits


def patterns(keys):
    # First assignment in the least significant bit.
    length = 1 << len(keys)
    mask = (1 << length) - 1
    values = {"0": 0, "1": mask}
    for j, key in enumerate(keys):
        values[key] = int.from_bytes(
            (bytes([0xAA, 0xCC, 0xF0][j : j + 1]) * (length // 8))
            if j < 3
            else (bytes(1 << (j - 3)) + b"\xff" * (1 << (j - 3))) * (length >> (j + 1)),
            "little",
        )
    return mask, values


def verify(graph, group, expected):
    wires = graph["nets"]
    launch = wires["samples"]
    data = wires["captured"]
    clk, rx, tx = (wires[t][0] for t in ("CLK", "RX", "TX"))
    inputs, outputs = SIZES[group]
    require(
        len(launch) == inputs and len(data) == len(wires["y"]) == outputs, "bank size"
    )
    require(
        len({*launch, *data, clk, rx, tx}) == inputs + outputs + 3,
        "register alias",
    )
    ff = {}
    gates = {}
    drivers = {clk, rx}
    kinds = Counter()
    for tag, par, signals in graph["cells"]:
        kinds[tag] += 1
        pins = {k: v[0] for k, v in signals.items() if len(v) == 1}
        require(len(pins) == len(signals), "invalid pins")
        if tag in ("SB_DFF", "SB_DFFSR", "SB_DFFSS"):
            pinset = {"Q", "C", "D"}
            if tag != "SB_DFF":
                pinset.add(tag[-1])
            require(
                set(pins) == pinset and pins["C"] == clk and not par, "clock or control"
            )
            dest = pins["Q"]
            ff[dest] = pins
        elif tag == "SB_CARRY":
            require(not par and set(pins) == {"I0", "I1", "CI", "CO"}, "carry")
            dest = pins["CO"]
            gates[dest] = None, [pins[q] for q in ("I0", "I1", "CI")]
        else:
            require(
                tag == "SB_LUT4" and set(pins) == {"I0", "I1", "I2", "I3", "O"}, "LUT"
            )
            dest = pins["O"]
            gates[dest] = int(par["LUT_INIT"], 2), [pins[f"I{i}"] for i in range(4)]
        require(type(dest) is int and dest not in drivers, "multiple driver")
        drivers.add(dest)
    require(set(ff) == {*launch, *data, tx}, "unexpected state")
    for q, d in zip(launch, [rx, *launch[:-1]], strict=True):
        require(ff[q] == {"Q": q, "D": d, "C": clk}, "shift")
    require(set(ff[tx]) == {"Q", "D", "C"}, "serial control")

    def evaluate(keys, parity):
        mask, values = patterns(keys)

        @cache
        def net(k):
            if k in values:
                return values[k]
            require(k in gates, "unexpected dependency")
            init, source = gates[k]
            args = [net(key) for key in source]
            if init is None:
                a, b, c = args
                return (a & b) | (a & c) | (b & c)
            # Reduce I0 first, then I1, I2 and I3. Each leaf is the
            # output bit at one complete four-pin address.
            tree = [mask if init >> i & 1 else 0 for i in range(16)]
            for choice in args:
                tree = [
                    u ^ ((u ^ v) & choice)
                    for u, v in zip(tree[::2], tree[1::2], strict=True)
                ]
            return tree[0]

        if parity:
            want = 0
            for k in data:
                want ^= values[k]
            require(net(ff[tx]["D"]) == want, "transmit parity")
        else:
            for k, q, y in zip(range(outputs), data, wires["y"], strict=True):
                pins = ff[q]
                value = net(pins["D"])
                if "R" in pins:
                    value &= mask ^ net(pins["R"])
                if "S" in pins:
                    value |= net(pins["S"])
                require(
                    net(y) == expected[k] and value == expected[k],
                    "wrong bit " + str(k),
                )
        net.cache_clear()

    evaluate(launch, False)
    evaluate(data, True)
    return dict(kinds)


def load():
    doc = json.loads((HERE / "frozen.json").read_bytes())
    raw = zlib.decompress((HERE / "obligations.json.z").read_bytes())
    require(
        hashlib.sha256(raw).hexdigest() == doc["proof_sha256"],
        "wrong primitive archive",
    )
    return doc, json.loads(raw)


def main():
    doc, archive = load()
    total = 0
    checks = 0
    for group, (n, m) in SIZES.items():
        expected = reference(group)
        require(len(archive[group]) == 3, "task count")
        for name, entry in archive[group].items():
            result = verify(entry["graph"], group, expected)
            require(
                result == doc["freeze"][group]["designs"][name]["metrics"]["types"],
                "primitive counts",
            )
            print(
                group,
                name,
                1 << n,
                "sample and",
                1 << m,
                "stored-word assignments",
                flush=True,
            )
            total += 1 << n
            checks += 1 << m
    print(
        "Verified",
        total,
        "sample and",
        checks,
        "stored-word assignments. No routing model needed.",
    )


if __name__ == "__main__":
    main()
