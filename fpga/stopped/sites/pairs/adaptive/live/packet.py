"""Bounded portable record of simulator returns, condition checks and paths."""

import argparse
import base64
import json
import lzma
import struct
from pathlib import Path

from ....check import formatted, need, sha
from . import run, score

CHUNK = 3584
GROUP = 7
LIMIT = 42
TAGS = ("receipt.json", "pins.bin", "sim.log", "traces.csv")


def encode(data):
    fields = (formatted(data[0]), *data[1:])
    # Store all frames verbatim, including replies withheld from the policy.
    header = struct.pack("<IIII", *(len(v) for v in fields))
    return lzma.compress(header + b"".join(fields), format=lzma.FORMAT_XZ, preset=6)


def decode(blob):
    need(0 < len(blob) <= 1000000, "compressed panel")
    dec = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=32 * 1024 * 1024)
    try:
        raw = dec.decompress(blob, max_length=3000001)
    except lzma.LZMAError as exc:
        raise ValueError("corrupt panel") from exc
    need(16 < len(raw) <= 3000000 and dec.eof and not dec.unused_data, "panel extent")
    lengths = struct.unpack_from("<IIII", raw)
    need(
        all(lengths) and sum(lengths) + 16 == len(raw) and lengths[0] < 16384,
        "member extent",
    )
    fields = []
    next_pos = 16
    for size in lengths:
        fields.append(raw[next_pos : next_pos + size])
        next_pos += size
    record = json.loads(fields[0])
    need(formatted(record) == fields[0], "noncanonical manifest")
    return record, *fields[1:]


def notices(blob):
    record, *_ = decode(blob)
    payload = base64.b64encode(blob).decode("ascii")
    parts = [payload[i : i + CHUNK] for i in range(0, len(payload), CHUNK)]
    need(len(parts) <= LIMIT, "use the uploaded archive for a larger run")
    prefix = f"TreePins {record['mode']} {record['part']} {sha(blob)}"
    return [f"{prefix} {j + 1} {len(parts)} {v}" for j, v in enumerate(parts)]


def restore(mode, part, lines):
    pieces = {}
    key = None
    for line in lines:
        marker, m, p, h, j, n, body = line.split()
        need(marker == "TreePins" and m == mode and int(p) == part, "panel identity")
        if key is None:
            key = h, int(n)
        need(
            key == (h, int(n)) and int(j) not in pieces and len(body) <= CHUNK,
            "panel continuity",
        )
        pieces[int(j)] = body
    need(
        key and sorted(pieces) == list(range(1, key[1] + 1)) and len(pieces) <= LIMIT,
        "missing piece",
    )
    blob = base64.b64decode("".join(pieces[k] for k in sorted(pieces)), validate=True)
    need(sha(blob) == key[0] and sorted(notices(blob)) == sorted(lines), "panel digest")
    return blob


def export(blob, out):
    data = decode(blob)
    result = score.verify(*data)
    out.mkdir(exist_ok=False, parents=True)
    for key, part in zip(TAGS, (formatted(data[0]), *data[1:]), strict=True):
        (out / key).write_bytes(part)
    (out / "summary.json").write_bytes(formatted(result))
    return result


def store(root):
    data = run.read(root)
    blob = encode(data)
    need(decode(blob) == data, "lossless archive")
    # A partial, unexpected or unvalidated process log must never be published.
    report = score.verify(*data)
    with (root / "summary.json").open("xb") as fp:
        fp.write(formatted(report))
    with (root / "returns.xz").open("xb") as fp:
        fp.write(blob)
    print(formatted(report).decode("ascii"))
    print("Panel", sha(blob), len(blob), "bytes", flush=True)
    chunks = notices(blob)
    need(restore(report["image"], report["part"], chunks) == blob, "round trip")
    print("Parts", len(chunks))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("--notice", type=int, choices=range(LIMIT // GROUP))
    ap.add_argument("--export", type=Path)
    args = ap.parse_args()
    if args.notice is not None:
        lines = notices((args.root / "returns.xz").read_bytes())
        offset = args.notice * GROUP
        for row in lines[offset : offset + GROUP]:
            print("::notice title=Digital adaptive returns::" + row)
    elif args.export:
        print(export(args.root.read_bytes(), args.export))
    else:
        store(args.root)
