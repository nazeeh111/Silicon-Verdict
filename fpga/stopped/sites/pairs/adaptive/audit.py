"""Repeat the proof from raw columns, independently of fit and controller."""

import os
import struct
import subprocess
import tempfile
import zlib
from hashlib import sha256
from pathlib import Path

from .lower import columns, need

HERE = Path(__file__).resolve().parent


def source():
    inventory = []
    for mode in ("four", "exchange4"):
        all_rows = columns(mode)
        kept = [row for j, row in enumerate(all_rows) if j != 42]
        inventory.extend(dict.fromkeys(kept))
    bytestreams = sorted({col for row in inventory for col in row})
    ids = {v: i for i, v in enumerate(bytestreams)}
    return (
        struct.pack(">H", len(bytestreams))
        + b"".join(bytestreams)
        + b"".join(struct.pack(">8H", *(ids[v] for v in row)) for row in inventory)
    )


def normalized(text):
    """The two programs traverse siblings in different orders."""
    it = iter(text.decode("ascii").splitlines())
    inventory = []
    for header in it:
        need(header.startswith("POLICY "), "header")
        queries = []
        for line in it:
            if line == "END":
                break
            queries.append(line)
        else:
            raise ValueError("missing policy delimiter")
        need(queries and len(set(queries)) == len(queries), "duplicate node")
        inventory.append((header, sorted(queries)))
    need(len(inventory) == 4, "four cost proofs")
    return inventory


def compare(result):
    address = struct.unpack_from(">65536H", result)
    dec = zlib.decompressobj()
    raw = dec.decompress((HERE / "address-map.z").read_bytes(), 131073)
    need(dec.eof and not dec.unused_data and not dec.unconsumed_tail, "compressed map")
    need(struct.pack("<65536H", *address) == raw, "address representatives")
    n = struct.unpack_from(">H", result, 131072)[0]
    reps = sorted(set(address))
    need(len(reps) == n == 781, "partition count")
    table = bytearray(struct.pack("<H", n))
    start = 131074
    for x in reps:
        codes = struct.unpack_from(">912H", result, start)
        need(address[x] == x, "representative")
        need(all(k <= i and codes[k] == k for i, k in enumerate(codes)), "word codes")
        table.extend(struct.pack("<913H", x, *codes))
        start += 1824
    need(
        sha256(table).hexdigest()
        == "6d2f260b3167df62c99d1d26f3b89f18194b291cddb7cf0578cf74dd615993d9",
        "all representative class labels",
    )
    actual = normalized(result[start:])
    expected = normalized((HERE / "choices.txt").read_bytes())
    need(actual == expected, "independent cost, root or decisions")
    for header, nodes in actual:
        print(header, "decisions", len(nodes))
    print(
        "All inputs, all optimal sums and least-address tie breaks agree. Digital only."
    )


def main():
    with tempfile.TemporaryDirectory() as root:
        binary = str(Path(root) / "proof")
        subprocess.run(
            [
                os.environ.get("CXX", "c++"),
                "-std=c++17",
                "-O3",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-pedantic",
                str(HERE / "audit.cc"),
                "-o",
                binary,
            ],
            check=True,
            timeout=600,
        )
        compare(subprocess.check_output([binary], input=source(), timeout=7200))


if __name__ == "__main__":
    main()
