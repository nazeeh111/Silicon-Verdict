"""Check archived E-series pin simulations offline. No device access."""

import argparse
import json
import struct
import zlib
from hashlib import sha256
from itertools import combinations
from pathlib import Path

ROOT = Path("fpga/dualpol/records")
SEAL = "9677400c3e908274705c76f0ec263ecb56ef3cabdaffe0ce20ea23bdbff8b15d"
IMAGES = {
    "E8": "carrytile-tagged",
    "E9": "carrytile-matched",
    "EA": "carryfliptile-tagged",
    "EB": "carryfliptile-matched",
}
SEQUENCES = (0, 1, 2, 3, 4, 5, 6, 23, 25, 25)
ADDRESSES = (*range(8), *range(16, 27))


def crc(data):
    value = 0
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = ((value << 1) ^ (7 if value & 128 else 0)) & 255
    return value


def predict(tx, *, ignore_hold=False):
    """Reconstruct the 19 read bytes directly from a checked request."""
    _, image, _, a, q0, q1, control, setting, token, _ = struct.unpack("<BBHIII4B", tx)
    carry = control & 1
    target = carry if setting & 64 and not ignore_hold else 1 - carry
    enables = (2, 1) if image in (0xEA, 0xEB) else (1, 2)
    words = [q0, q1]
    for lane, enable in enumerate(enables):
        if setting & enable:
            if setting & 128:
                invert = image in (0xE9, 0xEB) and bool(setting & (16 << lane))
                words[lane] = 0xFFFFFFFF if target != invert else 0
            else:
                words[lane] = (words[lane] + a + target) % (1 << 32)
    flags = 0xA4 | (carry << 1) | target
    taps = 0xFFFF * target
    return struct.pack("<IIIBBHBBB", *words, a, flags, setting, taps, token, 2, 0xE4)


def check(tx, rx):
    if len(rx) != 39:
        raise ValueError(f"expected 39 reply bytes, received {len(rx)}")
    if crc(rx):
        raise ValueError("reply CRC")
    if rx[:19] != b"\x5a" + tx[1:19]:
        raise ValueError("reply header or echo")
    for addr, want, got in zip(ADDRESSES, predict(tx), rx[19:38], strict=True):
        if got != want:
            raise ValueError(
                f"CRC valid, register {addr:02X} expected {want:02X}, received {got:02X}"
            )


def load(root=ROOT):
    manifest = (root / "archive.json").read_bytes()
    if sha256(manifest).hexdigest() != SEAL:
        raise ValueError("archive manifest changed")
    hashes = json.loads(manifest)["manifest"]["files"]
    records = {}
    for key, name in IMAGES.items():
        folder = root / name
        decoder = zlib.decompressobj()
        raw = decoder.decompress((folder / "frames.json.z").read_bytes(), 1_000_000)
        if not decoder.eof or decoder.unused_data:
            raise ValueError(f"{key} compressed record")
        prefix = f"audit/offset-reports/{name}/"
        for label, blob in (
            ("frames.json", raw),
            ("controller.bin", (folder / "controller.bin").read_bytes()),
        ):
            if sha256(blob).hexdigest() != hashes[prefix + label]:
                raise ValueError(f"{key} {label} digest")
        data = json.loads(raw)
        if data["decoded"] != [data["sessions"][i] for i in SEQUENCES]:
            raise ValueError(f"{key} pin/session disagreement")
        rows = {}
        for i, pair in zip(SEQUENCES, data["decoded"], strict=True):
            tx, rx = map(bytes.fromhex, pair)
            if (
                len(tx) != 20
                or tx[:4] != struct.pack("<BBH", 0xA5, int(key, 16), i)
                or crc(tx)
            ):
                raise ValueError(f"{key} sequence {i} request")
            check(tx, rx)
            rows[i] = tx, rx
        records[key] = rows
    return records


def shortest(records):
    """Compare lane bytes only. Exclude any probe with different input payloads."""
    common = [
        i
        for i in dict.fromkeys(SEQUENCES)
        if len({rows[i][0][4:19] for rows in records.values()}) == 1
    ]

    def distinguishes(group):
        return len(
            {tuple(rows[i][1][19:27] for i in group) for rows in records.values()}
        ) == len(IMAGES)

    for n in range(1, len(common) + 1):
        groups = [g for g in combinations(common, n) if distinguishes(g)]
        if groups:
            return groups
    raise ValueError("no distinguishing set")


def words(rx):
    return " ".join(f"{w:08X}" for w in struct.unpack_from("<II", rx, 19))


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?", choices=IMAGES)
    parser.add_argument("seq", nargs="?", type=int, choices=sorted(set(SEQUENCES)))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--reply", help="test one copied hex reply")
    group.add_argument(
        "--ignore-hold",
        action="store_true",
        help="inject a wrong carry launch at sequence 6",
    )
    args = parser.parse_args()
    if (args.image is None) != (args.seq is None) or (
        args.reply is not None and not args.image
    ):
        parser.error("supply both image and sequence")
    if args.ignore_hold and args.seq != 6:
        parser.error("--ignore-hold requires sequence 6")
    print("Offline simulation | hardware HOLD")
    records = load()
    if args.image is None:
        groups = shortest(records)
        if groups[0] != (0, 4):
            raise ValueError(f"unexpected shortest test {groups[0]}")
        print("40 archived pin replies passed.")
        print("Shortest tests using common inputs and lane words alone", *groups)
        print("ID    0  bypass          4  Direct only     6  carry held low")
        for key, rows in records.items():
            print(key, *(words(rows[i][1]) for i in (*groups[0], 6)), sep="   ")
        return
    tx, rx = records[args.image][args.seq]
    source = "archive"
    if args.ignore_hold:
        body = rx[:19] + predict(tx, ignore_hold=True)
        rx = body + bytes([crc(body)])
        source = "injected launch"
    elif args.reply is not None:
        rx = bytes.fromhex(args.reply)
        source = "supplied hex"
    print(f"{args.image} sequence {args.seq}  setting {tx[17]:02X}  {source}")
    print("TX", tx.hex())
    print("RX", rx.hex(), flush=True)
    check(tx, rx)
    print(
        f"PASS  Q0 Q1 {words(rx)}  carry {(rx[31] >> 1) & 1} -> {rx[31] & 1}  extra {rx[36]:02X}  status {rx[37]:02X}"
    )


if __name__ == "__main__":
    try:
        run()
    except (OSError, ValueError, zlib.error) as exc:
        raise SystemExit(f"STOP  {exc}") from None
