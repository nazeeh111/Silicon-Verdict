"""Rehearse all 24 frozen probes through the released firmware, in Icarus only."""

import json
import subprocess
import tempfile
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch


def observations(row, item):
    """Read targets in physical order. Reject any control, repeat or preload error."""
    from bench.model import check_bytes, require

    pins = item["stimulus"]
    errors, flags = check_bytes(row, pins, -1)
    require(not flags, "unusable control " + str(flags))
    lanes = item["lanes"]
    bit = item["output"]
    require(len(set(lanes)) == 4 and 0 <= bit <= 7, "target identity")
    require(errors <= set(lanes), "unexplained error in another arithmetic lane")

    def bits(name):
        return [(row[name][i] >> bit) & 1 for i in lanes]

    prior = bits("before")
    current = bits("after")
    require(len(set(prior)) == 1, "primary copies disagree")
    for i in lanes:
        if i in errors:
            require(
                row["after"][i] == (expected_byte(i, pins[2:]) ^ (1 << bit)),
                "off-target error",
            )
    old = prior[0]
    new = 1 - old
    order = [new] * 2 + [old] * 2
    if item["order"] == "alternative":
        order.reverse()
    else:
        require(item["order"] == "direct", "unknown prediction")
    if current == [new] * 4:
        return "new"
    if current == [old] * 4:
        return "old"
    if current[0] != current[1] or current[2] != current[3]:
        return "split"
    return "expected_order" if current == order else "reverse"


def expected_byte(index, pins):
    a, b = pins
    return ((a - b) if index < 8 else (5 * a + 7 * b)) % 256


def mutate(row, item):
    """Exercise the decoder on deliberate changes to ideal outputs, never on traces."""
    flips = 0
    for pattern in range(16):
        broken = deepcopy(row)
        for i, lane in enumerate(item["lanes"]):
            if (pattern >> i) & 1:
                for field in ("after", "again"):
                    broken[field][lane] ^= 1 << item["output"]
        prediction = {0: "new", 15: "old"}
        direct = item["order"] == "direct"
        prediction[3] = "reverse" if direct else "expected_order"
        prediction[12] = "expected_order" if direct else "reverse"
        if observations(broken, item) != prediction.get(pattern, "split"):
            raise ValueError("classification")
        flips += 1
    for k, i in [
        ("before", 2),
        ("diag", 4),
        ("again", 3),
        ("repeat", 15),
        ("repeat", 1),
    ]:
        broken = deepcopy(row)
        for field in ("after", "again") if k == "repeat" else (k,):
            broken[field][i] ^= 1
        try:
            observations(broken, item)
        except ValueError:
            flips += 1
        else:
            raise ValueError("bad reference accepted")
    return flips


def run(base):
    from bench.rtl import TB, Tap, require, sv_board

    table = json.loads((base.parent / "checks/probes.json").read_bytes())
    items = [x for entries in table["cases"].values() for x in entries.values()]
    require(len(items) == 24, "incomplete trial roster")
    d = base / "build"
    d.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=d, ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        (folder / "driver.sv").write_text(TB)
        with (
            (folder / "steps.txt").open("w") as stream,
            patch.object(sv_board, "sleep_ms", lambda _: None),
        ):
            tt = Tap(stream)
            trials = [sv_board.trial(tt, r["stimulus"], -1, tt.pulse) for r in items]
        edges = [
            s
            for s in (folder / "steps.txt").read_text().splitlines()
            if s.startswith("1 ")
        ]
        require(
            len(edges) == 9 * 24
            and all(
                row == "1 1 0 208" for j, row in enumerate(edges) if j % 9 in (7, 8)
            ),
            "burst command",
        )
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-s",
                "sv_bench_replay",
                "-o",
                "sim",
                str(base / "src/project.v"),
                "driver.sv",
            ],
            cwd=folder,
            check=True,
            timeout=90,
        )
        out = subprocess.check_output(["vvp", "sim"], cwd=folder, text=True, timeout=90)
        data = [int(x.split()[1]) for x in out.splitlines() if x.startswith("SVBYTE ")]
        require(len(data) == tt.position == 24 * 54, "read count")
    checked = 0
    for t, item in zip(trials, items, strict=True):
        for k in ("before", "after", "again", "diag"):
            t[k] = [data[i] for i in t[k]]
        require(observations(t, item) == "new", "zero-delay oracle")
        require(
            all(
                t["after"][i] == expected_byte(i, t["vector"][2:])
                for i in item["lanes"]
            ),
            "independent arithmetic",
        )
        checked += mutate(t, item)
    require(checked == 504, "partial fault table")
    print(
        "24 frozen probes, 1296 simulated byte reads, 504 decoder checks. No hardware or timing credit."
    )


if __name__ == "__main__":
    run(Path(__file__).resolve().parent)
