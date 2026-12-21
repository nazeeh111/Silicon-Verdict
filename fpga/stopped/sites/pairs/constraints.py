"""Compute the exact nonempty distinguishing sets after the frozen transfer test."""

import argparse
import gzip
import json
from collections import Counter
from functools import lru_cache
from itertools import combinations
from pathlib import Path

from .. import diagnosis
from ..check import MODES, need, sha
from . import archive, simulate

ALL = (1 << 65536) - 1
AFTER = "ec1a0fda6327578bd5141d10146e60ae3c3a424a"


def constraints(columns, rows):
    distinct = {}
    for i, r in enumerate(rows):
        if i != 42:
            distinct.setdefault(tuple(r[2:10]), i)
    need(len(set(columns)) == len(columns), "stored columns must be unique")

    @lru_cache(maxsize=4096)
    def diff(i, j):
        return diagnosis.different(columns[i], columns[j])

    for a, b in combinations(distinct, 2):
        mask = 0
        for u, v in zip(a, b, strict=True):
            if u != v:
                mask |= diff(min(u, v), max(u, v))
                if mask == ALL:
                    break
        need(mask, "merged classes")
        yield mask, distinct[a], distinct[b]


def collect(verbose=False):
    data = {key: (Counter(), {}) for key in ("detect", "diagnose")}
    transfer = (simulate.HERE / "transfer/outcomes.json").read_bytes()
    for mode in MODES:
        cols, rows, doc, _ = archive.inputs(mode)
        evidence = json.loads(transfer)["results"][mode]
        need(evidence["samples"] == doc["outputs"]["samples.bin"], "different cohort")
        n = 0
        for mask, i, j in constraints(cols, rows):
            n += 1
            for key in ("diagnose",) if i else ("diagnose", "detect"):
                counts, first = data[key]
                counts[mask] += 1
                first.setdefault(mask, [mode, i, j])
            if verbose and n % 20000 == 0:
                print(mode, n, [(k, len(x[0])) for k, x in data.items()], flush=True)
        need(
            n == evidence["arithmetic_classes"]["distinct_pairs"], "missing constraints"
        )
    return data


def dump(data, file):
    with gzip.open(file, "xt", encoding="ascii", compresslevel=3) as stream:
        stream.write(
            sha((simulate.HERE / "transfer/outcomes.json").read_bytes()) + "\n"
        )
        for key, (counts, first) in data.items():
            for flags, weight in counts.items():
                stream.write(json.dumps([key, hex(flags), weight, first[flags]]) + "\n")


def read(file):
    data = {key: (Counter(), {}) for key in ("detect", "diagnose")}
    with gzip.open(file, "rt", encoding="ascii") as stream:
        need(
            stream.readline().strip()
            == sha((simulate.HERE / "transfer/outcomes.json").read_bytes()),
            "cache revision",
        )
        for line in stream:
            key, bits, weight, pair = json.loads(line)
            mask = int(bits, 16)
            count, first = data[key]
            need(0 < mask <= ALL and weight > 0 and mask not in first, "invalid record")
            count[mask] = weight
            first[mask] = pair
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dump", type=Path)
    opt = cli.parse_args()
    data = collect(True)
    for key, (counts, reps) in data.items():
        print(
            key,
            len(counts),
            sum(counts.values()),
            Counter(v.bit_count() for v in counts).most_common(8),
            min(k.bit_count() for k in counts),
        )
    if opt.dump:
        dump(data, opt.dump)
        need(read(opt.dump) == data, "cache mismatch")
