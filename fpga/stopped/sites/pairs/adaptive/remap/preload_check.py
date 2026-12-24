"""Cross-check the constant-preload tables by literal pair comparison."""

import csv
import json
import os
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

from ....check import need, sha
from ...minimum import Image

HERE = Path(__file__).resolve().parent
NAMES = ("original", "exchanged", "remap", "remap_exchange")
TASKS = ("short", "order", "protected", "correcting")


def source(index):
    mode = ("four", "exchange4")[index % 2]
    if index < 2:
        im = Image(mode)
        rows = [im.samples[g[0]][:8] for g in im.groups]
    else:
        folder = HERE / "records" / mode
        raw = (folder / "index.json").read_bytes()
        gz = (folder / "columns.bin.gz").read_bytes()
        ledger = json.loads((folder / "receipt.json").read_bytes())["inputs"]
        need(
            ledger["index.json"] == sha(raw) and ledger["columns.bin.gz"] == sha(gz),
            "mapping",
        )
        info = json.loads(raw)
        body = zlib.decompress(gz, 31)
        need(len(body) == info["columns"] * 65536, "columns")
        vectors = [body[j : j + 65536] for j in range(0, len(body), 65536)]
        rows = list(
            dict.fromkeys(tuple(vectors[k] for k in row[2:10]) for row in info["rows"])
        )
    columns = {}
    cells = [columns.setdefault(col, len(columns)) for row in rows for col in row]
    need(len(rows) == (486, 426, 453, 397)[index], "classes")
    return (
        struct.pack(">HH", len(columns), len(rows))
        + b"".join(columns)
        + struct.pack(f">{len(cells)}H", *cells)
    )


def check(tmp, expected):
    command = tmp / "independent"
    subprocess.run(
        [
            os.environ.get("CXX", "c++"),
            "-O3",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-pedantic",
            "-std=c++17",
            str(HERE / "preload.cc"),
            "-o",
            str(command),
        ],
        check=True,
        timeout=900,
    )
    tables = {"orders.csv": [], "rows.csv": []}
    for index, name in enumerate(NAMES):
        out = subprocess.check_output([str(command)], input=source(index), timeout=1800)
        for q, line in zip(range(256), out.decode("ascii").splitlines(), strict=True):
            fields = line.split()
            need(len(fields) == 21 and int(fields[0]) == q, "domain")
            for j, key in enumerate(TASKS):
                tables["orders.csv"].append(
                    [name, str(q), key, *fields[1 + 4 * j : 5 + 4 * j]]
                )
            tables["rows.csv"].append([name, str(q), *fields[17:]])
        print(name, "all rows and 1,024 schedules compared", flush=True)
    for k, rows in tables.items():
        if expected:
            with (HERE / k).open(newline="", encoding="ascii") as f:
                body = list(csv.reader(f))
            need(sorted(body[1:]) == sorted(rows), "independent result " + k)
        print(k, len(rows))
    return tables


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        check(Path(d), True)
