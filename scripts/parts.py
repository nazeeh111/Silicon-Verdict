"""Transport the exact offline Git bundle as release files below 2 GiB.

The independent digest is the entry for Silicon-Verdict.bundle in SHA256SUMS.
No network access, archive extraction, branch updates, or file replacements.
"""

import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

BUNDLE = "Silicon-Verdict.bundle"
INDEX = BUNDLE + ".json"
BLOCK = 1024 * 1024
LIMIT = 2 * 1024 * BLOCK
SCHEMA = "sv-bundle-parts-1"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def expected(folder):
    hashes = []
    for row in (folder / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        value, name = row.split("  ", 1)
        if name == BUNDLE:
            hashes.append(value)
    require(
        len(hashes) == 1 and re.fullmatch("[0-9a-f]{64}", hashes[0]),
        "missing or ambiguous bundle hash",
    )
    return hashes[0]


def part(number):
    return f"{BUNDLE}.{number:04d}"


def split(source, target, size=768 * BLOCK):
    require(type(size) is int and 0 < size < LIMIT, "invalid part size")
    wanted = expected(source)
    src = source / BUNDLE
    require(src.is_file() and not src.is_symlink(), "source bundle")
    length = src.stat().st_size
    count = (length + size - 1) // size
    require(1 <= count <= 9999, "part count")
    target.mkdir(parents=True, exist_ok=False)
    data = []
    full = hashlib.sha256()
    with src.open("rb") as stream:
        for i in range(count):
            filename = part(i + 1)
            left = min(size, length - i * size)
            record = {"name": filename, "bytes": left}
            digest = hashlib.sha256()
            with (target / filename).open("xb") as output:
                while left:
                    piece = stream.read(min(left, BLOCK))
                    require(piece, "incomplete source")
                    full.update(piece)
                    digest.update(piece)
                    output.write(piece)
                    left -= len(piece)
            data.append({**record, "sha256": digest.hexdigest()})
            print("Wrote", filename, digest.hexdigest(), flush=True)
        require(
            not stream.read(1) and full.hexdigest() == wanted, "changed source bundle"
        )
    index = {
        "schema": SCHEMA,
        "file": BUNDLE,
        "bytes": length,
        "sha256": wanted,
        "parts": data,
    }
    with (target / INDEX).open("x", encoding="ascii", newline="\n") as receipt:
        receipt.write(json.dumps(index, sort_keys=True, indent=2) + "\n")
    return index


def read(source, sink=None, manifest=None):
    wanted = expected(manifest or source)
    index = json.loads((source / INDEX).read_bytes())
    require(
        index["file"] == BUNDLE
        and index["schema"] == SCHEMA
        and type(index["bytes"]) is int
        and index["bytes"] > 0
        and index["sha256"] == wanted,
        "index does not match SHA256SUMS",
    )
    members = index["parts"]
    require(
        isinstance(members, list) and 1 <= len(members) <= 9999, "incorrect part count"
    )
    names = {x.name for x in source.glob(BUNDLE + ".[0-9]*")}
    require(
        names == {part(i + 1) for i in range(len(members))}, "missing or extra part"
    )
    full = hashlib.sha256()
    total = 0
    for i, item in enumerate(members, 1):
        name = part(i)
        src = source / name
        require(
            name == item["name"]
            and src.is_file()
            and not src.is_symlink()
            and type(item["bytes"]) is int
            and 0 < item["bytes"] < LIMIT
            and item["bytes"] == src.stat().st_size,
            "part mismatch " + name,
        )
        digest = hashlib.sha256()
        with src.open("rb") as stream:
            for piece in iter(lambda: stream.read(BLOCK), b""):
                full.update(piece)
                digest.update(piece)
                total += len(piece)
                if sink is not None:
                    sink.write(piece)
        require(digest.hexdigest() == item["sha256"], "part changed " + name)
    require(total == index["bytes"] and full.hexdigest() == wanted, "changed bundle")
    print("Verified", len(members), "parts", total, "bytes", wanted)
    return wanted


def join(source):
    final = source / BUNDLE
    require(not final.exists() and not final.is_symlink(), "bundle already exists")
    # Publish only the successfully checked file. link() fails if the name appeared
    # while checking, and leaves an existing file intact.
    with tempfile.NamedTemporaryFile(
        dir=source, prefix=".assembling-", delete_on_close=False
    ) as output:
        read(source, output)
        output.close()
        os.link(output.name, final)
    return final


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_subparsers(required=True, dest="command")
    make = mode.add_parser(
        "split",
        help="read the published archive checksum and write parts in a new directory",
    )
    make.add_argument("directory", type=Path)
    make.add_argument("target", type=Path)
    make.add_argument("--mib", type=int, default=768)
    for k in ("check", "join"):
        mode.add_parser(k).add_argument("directory", type=Path)
    args = cli.parse_args()
    if args.command == "split":
        split(args.directory, args.target, args.mib * BLOCK)
        read(args.target, manifest=args.directory)
    elif args.command == "check":
        read(args.directory)
    else:
        print("Joined", join(args.directory))
