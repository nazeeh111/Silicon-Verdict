"""Reconstruct the published settled terminal streams from the routed logic.

Each input word supplies two ASCII rows in lexicographic signal order. Each
row has one bit per terminal and one LF. This reconstructs the exact bytes
whose hashes were saved by the gate simulator, with bounded scratch space.
"""

import argparse
import gzip
import hashlib
import json
import mmap
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import gates


def chunks(planes, n, block=2048):
    """Transpose consecutive chunks of the before/after bit planes."""
    require(planes and n > 0 and block > 0, "matrix shape")
    columns = sorted(planes)
    width = 1 + len(columns)
    for start in range(0, n, block):
        rows = min(block, n - start)
        mask = (1 << rows) - 1
        output = bytearray(b"\n") * (2 * rows * width)
        for offset, key in enumerate(columns):
            before, after = planes[key]
            for pos, bits in ((offset, before), (offset + width, after)):
                s = f"{(bits >> start) & mask:0{rows}b}"
                output[pos :: 2 * width] = s[::-1].encode("ascii")
        yield bytes(output)


def receipt(mode):
    body = (gates.HERE / "records/gate-replay.json").read_bytes()
    require(
        digest(body)
        == "dc539b17fb7d2a031c802428514111ca48797a0f42ac606d69d633af78159ad1",
        "gate census receipt changed",
    )
    log = json.loads(body)
    require(
        log["physical"] is log["approved"] is False and mode in gates.COUNTS, "evidence"
    )
    return log["records"][mode]["report"]


def source(mode):
    report = receipt(mode)
    net, _, models = gates.inputs(mode)
    planes, drivers, owners = gates.terminal_data(mode, net)
    require(
        report["mode"] == mode
        and report["captures"] == gates.N
        and report["terminals"] == len(planes) == gates.COUNTS[mode]
        and report["physical"] is report["approval"] is False
        and report["net_sha256"] == digest(net)
        and report["models"] == {k: digest(v) for k, v in models.items()}
        and report["bench_sha256"] == digest(gates.bench(drivers).encode())
        and report["drivers_sha256"] == digest(formatted(drivers))
        and report["owners_sha256"] == digest(formatted(owners))
        and report["planes_sha256"] == gates.key(planes),
        "different driver census",
    )
    return planes, report


def location(mode):
    require(mode in gates.COUNTS, "unknown layout")
    return gates.HERE / "records" / (mode + "-terminals.bin.gz")


def decode(mode, raw):
    doc = receipt(mode)
    n = gates.N // 8
    size = gates.COUNTS[mode] * 2 * n
    require(len(raw) > size and digest(raw) == doc["planes_sha256"], "wrong recording")
    labels = json.loads(raw[:-size])
    require(
        labels == sorted(set(labels))
        and len(labels) == gates.COUNTS[mode]
        and formatted(labels) == raw[:-size],
        "wrong terminal order",
    )
    bits = memoryview(raw)[-size:]
    result = {}
    for j, key in enumerate(labels):
        part = bits[2 * j * n : 2 * (j + 1) * n]
        result[key] = (
            int.from_bytes(part[:n], "little"),
            int.from_bytes(part[n:], "little"),
        )
    require(gates.key(result) == doc["planes_sha256"], "readback")
    return result, doc


def stored(mode):
    with gzip.open(location(mode), "rb") as file:
        raw = file.read(18 * 1024**2)
        require(not file.read(1), "oversize recording")
    return decode(mode, raw)


def retain(mode, path):
    """Take all bits from an original simulation dump, verifying the published raw and column digests."""
    planes, report = source(mode)
    width = len(planes) + 1
    buf = bytearray(formatted(sorted(planes)))
    with path.open("rb") as stream:
        require(
            hashlib.file_digest(stream, "sha256").hexdigest()
            == report["output_sha256"],
            "wrong saved stream",
        )
    with (
        path.open("rb") as stream,
        mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as rows,
    ):
        require(
            len(rows) == width * 2 * gates.N
            and rows[width - 1 :: width] == b"\n" * (2 * gates.N),
            "recording size",
        )
        for offset in range(width - 1):
            for pos in (offset, offset + width):
                column = rows[pos :: 2 * width]
                buf.extend(int(column[::-1], 2).to_bytes(gates.N // 8, "little"))
    require(decode(mode, buf)[0] == planes, "gate solver disagreement")
    with location(mode).open("xb") as out:
        out.write(gzip.compress(buf, compresslevel=9, mtime=0))
    require(stored(mode)[0] == planes, "changed terminal dump")


def stream(mode, *, read=None, write=None, gate_model=False):
    planes, doc = source(mode) if gate_model else stored(mode)
    h = hashlib.sha256()
    size = 0
    for blob in chunks(planes, gates.N):
        if read is not None:
            require(read.read(len(blob)) == blob, f"different data after {size} bytes")
        if write is not None:
            require(write.write(blob) == len(blob), "incomplete write")
        h.update(blob)
        size += len(blob)
    if read is not None:
        require(not read.read(1), "trailing bytes")
    require(
        h.hexdigest() == doc["output_sha256"]
        and size == doc["checked_states"] + 2 * gates.N,
        "different reference stream",
    )
    return size, h.hexdigest()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=gates.COUNTS)
    cli.add_argument(
        "--fetch", action="store_true", help="retrieve missing pinned Liberty inputs"
    )
    cli.add_argument(
        "--from-logic",
        action="store_true",
        help="recalculate terminal values independently from the gate netlist",
    )
    one = cli.add_mutually_exclusive_group()
    one.add_argument(
        "--compare", type=Path, help="check every byte of a saved rows.bin"
    )
    one.add_argument(
        "--out",
        type=Path,
        help="write a new complete stream without replacing any file",
    )
    x = cli.parse_args()
    require(not x.fetch or x.from_logic, "--fetch requires --from-logic")
    if x.from_logic:
        gates.verify_logic(x.fetch)
    if x.compare:
        with x.compare.open("rb") as f:
            result = stream(x.mode, gate_model=x.from_logic, read=f)
    elif x.out:
        # Verify before exporting. A separate read also catches a truncated copy.
        checked = stream(x.mode, gate_model=x.from_logic)
        with x.out.open("xb") as f:
            result = stream(x.mode, gate_model=x.from_logic, write=f)
        with x.out.open("rb") as f:
            require(
                checked == result
                and hashlib.file_digest(f, "sha256").hexdigest() == result[1],
                "output bytes",
            )
    else:
        result = stream(x.mode, gate_model=x.from_logic)
    print(x.mode, *result, "bytes and SHA-256. Reconstructed gate data only.")


if __name__ == "__main__":
    main()
