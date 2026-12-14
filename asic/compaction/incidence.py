"""Full strict membership, one little-endian bit per initial word."""

import gzip
from argparse import ArgumentParser
from pathlib import Path

from asic.product import chains, integrated, projection, routed
from bench.panels import catalog
from benchmark.product.truth import INPUTS, MASK
from manufacturing.records import digest, require

HERE = Path(__file__).resolve().parent
RELATION = HERE / "membership.bin.gz"
SCOPE = HERE / "plan.md"
PLAN = "a541bd5ff9650d4c3c30e070889d8bbf9bdfe5c10af245e41cb326ee127f78be"
PIN = "ae1a23b8ca1de89cddb47c3065635c4165ed8cb0e4655c257ca19637ac10f921"
BITS = 16
WIDTH = 8192
PAIRS = chains.COMPARISONS


def derive():
    require(digest(SCOPE.read_bytes()) == PLAN, "specification")
    logic = routed.read()
    circuit = integrated.Circuit(logic["net"])
    menu = catalog.read("mask")
    require(digest(logic["net"].encode()) == menu["netlist"], "wrong gate archive")
    expected = projection.replay("mask")["grid"]
    data = bytearray()
    for launch, bit, levels, changes, paths, masks, pairs, six in chains.windows(
        circuit
    ):
        if bit == 0:
            flags = [
                projection.forward(w, launch, v)
                for w, v in zip(circuit.words, levels, strict=True)
            ]
            print("Auditing launch", launch, flush=True)
        target = expected[16 * launch + bit]
        strict = [bank[bit][0] for bank in flags]
        extra = [bank[bit][1] for bank in flags]
        key = digest(
            b"".join(v.to_bytes(WIDTH, "little") for v in [changes, *strict, *extra])
        )
        require(
            (target["launch"], target["bit"], target["masks"]) == (launch, bit, key)
            and masks == strict
            and changes.bit_count() == target["changes"],
            "different gate traversal",
        )
        independently = projection.support(strict)
        for i, j in PAIRS:
            mask = pairs[i, j]
            slot = f"p{i}{j}-{launch}-{bit}"
            name = f"pair{i}{j}"
            require(
                mask == independently[name]
                and mask.bit_count() == target["strict"][name]
                and (bool(mask) == (slot in menu["vectors"])),
                "position set",
            )
            if mask:
                first = (mask & -mask).bit_length() - 1
                require(
                    [first, first ^ (1 << launch)] == menu["vectors"][slot]["operands"],
                    "different first",
                )
            data.extend(mask.to_bytes(WIDTH, "little"))
    return bytes(data)


def decode(raw):
    require(len(raw) == BITS * BITS * 3 * WIDTH, "wrong relation dimensions")
    return [
        [
            int.from_bytes(raw[i : i + WIDTH], "little")
            for i in range(l * 48 * WIDTH, (l + 1) * 48 * WIDTH, WIDTH)
        ]
        for l in range(BITS)
    ]


def read():
    raw = gzip.decompress(RELATION.read_bytes())
    require(
        digest(raw) == PIN and digest(SCOPE.read_bytes()) == PLAN,
        "changed relation or protocol",
    )
    return decode(raw)


def cases(table):
    """Local column 3*b+p. Directed column 2*(3*b+p)+d, where d is V[b]."""
    for launch, levels in enumerate(table):
        yield "position", launch, None, {k: m for k, m in enumerate(levels) if m}
        for start in [0, 1]:
            stimulus = INPUTS[launch] if start else MASK ^ INPUTS[launch]
            entries = {}
            for k, mask in enumerate(levels):
                bit = k // 3
                pre = INPUTS[bit] ^ (MASK if bit == launch else 0)
                for v in [0, 1]:
                    region = mask & stimulus & (pre if v else MASK ^ pre)
                    if region:
                        entries[2 * k + v] = region
            yield "directed", launch, start, entries


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    cli.add_argument("--raw", action="store_true")
    a = cli.parse_args()
    if a.issue:
        require(PIN is None, "already bound")
        raw = derive()
        with RELATION.open("xb") as f:
            f.write(gzip.compress(raw, compresslevel=9, mtime=0))
        print("INCIDENCE", digest(raw), len(raw))
        table = decode(raw)
    else:
        table = read()
        if a.raw:
            require(
                derive() == gzip.decompress(RELATION.read_bytes()),
                "membership mismatch",
            )
    for method in ("position", "directed"):
        sizes = [len(row) for mode, _, _, row in cases(table) if mode == method]
        print(method, sum(sizes), sizes)
