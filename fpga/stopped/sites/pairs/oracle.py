"""Independent two-inversion check on the decoded expressions, evaluated 65,536 ways."""

import argparse
import json
from contextlib import nullcontext
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
from pathlib import Path

from .. import archive, echo, intervene
from .. import transition as t
from ..check import MODES, formatted, need, sha
from . import simulate as s


@lru_cache(maxsize=1024)
def octets(bits):
    """Transpose eight binary planes. The low bit of operand A varies fastest."""
    value = 0
    for j, plane in enumerate(bits):
        buf = b"".join(
            map(intervene.SPREAD.__getitem__, plane.to_bytes(t.UNIT, "little"))
        )
        value |= int.from_bytes(buf, "little") << j
    return value.to_bytes(t.COUNT, "little")


def columns(mode):
    trial = t.Trial(mode, archive.read(mode))
    mapped = echo.identify(trial)
    state = echo.assignments(trial, mapped)
    sites = intervene.panel(trial)
    sites_by_id = {i + 1: r["q"] for i, r in enumerate(sites)}
    need(
        s.inputs(mode)["sites.json"] == formatted(sites), "different fanout populations"
    )
    need(
        s.digest(s.HERE.parent / "inversions" / (mode + ".json"))
        == {
            "four": "bfc6116b254719c598cdca3a6e350d2fb9e3529ef1247a9352ad2ac6d2c41fca",
            "exchange4": "728ef7dc31439bb20196557e1a93caf7cd24cc8f627419adcaba79142253fd56",
        }[mode],
        "single intervention population",
    )
    cases = json.loads((s.HERE.parent / "inversions" / (mode + ".json")).read_bytes())[
        "cases"
    ]
    need(sites == [r["target"] for r in cases[1:]], "targets changed")
    gates = trial.net.gates
    original = gates.copy()
    for j, tags in enumerate(
        [(), *((k,) for k in range(1, 43)), *combinations(range(1, 42), 2)]
    ):
        need((tags + (0, 0))[:2] == s.CASES[j], "case order")
        for idx in tags:
            output = sites_by_id[idx]
            source = original[output]
            gates[output] = source._replace(tree=("!", source.tree))
        try:
            planes = trial.updates(47, state)
        finally:
            for idx in tags:
                gates[sites_by_id[idx]] = original[sites_by_id[idx]]
        need(len(planes) == 80 and gates == original, "changed network")
        yield tuple(octets(planes[k : k + 8]) for k in range(0, 80, 8))


def interleave(row):
    need(len(row) == 10 and all(len(u) == t.COUNT for u in row), "column size")
    buf = bytearray(t.COUNT * 10)
    for i, column in enumerate(row):
        buf[i::10] = column
    return bytes(buf)


def predictions(mode):
    h = sha256()
    for j, row in enumerate(columns(mode)):
        data = interleave(row)
        h.update(data)
        yield j, data, h


def check_pair(actual, predicted, index):
    if actual == predicted:
        return
    need(len(actual) == len(predicted), "short observation")
    pos = next(
        i for i, (u, v) in enumerate(zip(actual, predicted, strict=True)) if u != v
    )
    name = (*range(6, 14), 0, 5)[pos % 10]
    raise ValueError(
        f"case {index} {s.CASES[index]} input {pos // 10} address {name} expected {predicted[pos]} saw {actual[pos]}"
    )


def run(mode, folder=None, verbose=False):
    if folder:
        review = s.review(mode, folder)
    checks = []
    mutant = None
    with (folder / "samples.bin").open("rb") if folder else nullcontext() as source:
        for j, expected, h in predictions(mode):
            if source:
                check_pair(source.read(s.SIZE), expected, j)
                if j == 43:
                    mutant = (folder / "second-disabled.bin").read_bytes()
                    need(sha(mutant) == checks[1], "unexpected mutant")
                    need(mutant != expected, "disabled site masked in case 43")
            checks.append(sha(expected))
            if verbose and (j == 42 or not (j + 1) % 100):
                print(mode, j + 1, h.hexdigest(), flush=True)
        if source:
            need(
                not source.read(1)
                and h.hexdigest() == review["outputs"]["samples.bin"],
                "trailing or changed samples",
            )
    need(len(checks) == len(s.CASES), "missing cases")
    return {
        "mode": mode,
        "checks": checks,
        "concatenated": h.hexdigest(),
        "total": s.SIZE * len(checks),
        "physical": False,
        "decision": "HOLD",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--compare", type=Path)
    parser.add_argument(
        "--save", type=Path, help="write predictions only, for local comparison"
    )
    cli = parser.parse_args()
    results = run(cli.mode, cli.compare, True)
    if cli.save:
        with cli.save.open("xb") as f:
            f.write(formatted(results))
    print("Decoded logic", results["concatenated"], results["total"], "bytes")
    if cli.compare:
        print("All sequential samples agree. Simulation only. HOLD")
