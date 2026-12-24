"""Rebuild the four optimized trees from data, before consulting their records."""

import argparse
import os
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

from . import controller as c


def calculate(tool, source, tmp):
    binary = tmp / tool
    subprocess.run(
        [
            os.environ.get("CXX", "c++"),
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-pedantic",
            "-Werror",
            "-O3",
            str(c.HERE / (tool + ".cc")),
            "-o",
            str(binary),
        ],
        check=True,
        timeout=600,
    )
    return subprocess.check_output([str(binary)], input=source, timeout=7200)


def build():
    classes = c.rows(c.catalog())
    columns = {}
    labels = [columns.setdefault(v, len(columns)) for row in classes for v in row]
    data = struct.pack(f"<{len(labels) + 2}H", len(classes), len(columns), *labels)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        scan = calculate("partitions", data + b"".join(columns), tmp)
        _, reps = c.read_map(scan)
        _, table = c.responses(classes, reps)
        print(len(classes), "classes,", len(reps), "distinct partitions", flush=True)
        fitted = calculate("optimal", table, tmp)
    return scan, c.serialize(c.parse(fitted))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--export", type=Path, help="new directory to receive both products"
    )
    dest = ap.parse_args().export
    scan, policies = build()
    if dest:
        dest.mkdir(exist_ok=False, parents=True)
        (dest / "address-map.z").write_bytes(zlib.compress(scan, 9))
        (dest / "choices.txt").write_bytes(policies)
    else:
        c.need(c.from_disk() == scan, "partition replay")
        c.need((c.HERE / "choices.txt").read_bytes() == policies, "optimizer replay")
        print(
            "Matched all 65,536 address representatives and every query in four policies."
        )


if __name__ == "__main__":
    main()
