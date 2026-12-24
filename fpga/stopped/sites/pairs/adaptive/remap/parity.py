"""Verify the arithmetic detection pattern for every A,Q and retained fault."""

import csv

from ....check import MODES, need
from . import guards, record

# Residues discovered by examination of the complete remapped responses.
RESIDUES = {10, 11, 22, 23, 34, 35, 38, 39, 46, 47, 50, 51, 58, 59, 62, 63}
CHALLENGERS = {"four": ((9, 11),), "exchange4": ((22, 0), (26, 30))}


def enabled(q):
    return bool((q & 19).bit_count() % 2)


def test(mode, gate, x):
    need(
        mode in CHALLENGERS
        and gate in CHALLENGERS[mode]
        and type(x) is int
        and 0 <= x < 65536,
        "unknown combination",
    )
    return enabled(x // 256) if gate == (22, 0) else x % 64 in RESIDUES


def compare():
    for mode in MODES:
        traces = guards.read(mode, record.BASE / mode)
        known = dict(traces)
        report, tests = guards.identify(traces)
        need(
            tuple(tuple(p["pair"]) for p in report["challengers"]) == CHALLENGERS[mode],
            "trial selection",
        )
        for gate, diff in zip(CHALLENGERS[mode], tests, strict=True):
            exposed = bytes(test(mode, gate, x) for x in range(65536))
            need(diff == exposed, "detection rule")
            need(known[gate][8:] == known[0, 0][8:], "echo behavior")
            print(mode, gate, sum(exposed), "distinguishing addresses")
    total = sum(
        all(test(mode, g, x) for mode in MODES for g in CHALLENGERS[mode])
        for x in range(65536)
    )
    need(total == 8192, "joint count")
    with (guards.HERE / "rows.csv").open(encoding="ascii", newline="") as f:
        rows = list(csv.DictReader(f))
    need(len(rows) == 1024, "preload rows")
    for item in rows:
        bad = item["image"] == "remap_exchange" and not enabled(int(item["q"]))
        need(
            int(item["unresolved_classes"]) == 54 * bad
            and int(item["tied_pairs"]) == 27 * bad,
            "Q row",
        )
    print("All three interventions exposed together on", total, "of 65536 inputs.")


if __name__ == "__main__":
    compare()
