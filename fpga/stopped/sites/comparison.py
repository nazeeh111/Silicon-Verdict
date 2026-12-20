"""Test where the 19-edge count changes and where it does not.

The alternate sequence came from an independent review after the primary
study. Its weaker objective distinguishes the arithmetic bits only from
each other. An unrelated register can still have exactly the same history.
"""

import argparse
import os
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from . import archive, check, program, simulate
from .check import HERE, MODES, formatted, need, sha

STORE = HERE / "alternatives"
ALTERNATE = [
    [213, 15, 1, 5, 6, 240],
    [205, 51, 1, 3, 7, 204],
    [0, 85, 0, 0, 10, 170],
    [0, 0, 0, 0, 11, 255],
]


def cases():
    rows = check.programs()[1]["new"]
    drop = [v.copy() for v in rows]
    drop[2][2] = 0
    return {"original": rows, "remove": drop, "weaker": ALTERNATE}


def compare(mode):
    scores = {}
    for label, rows in cases().items():
        traces, edges, wire = check.history(mode, rows)
        values = check.census(traces, edges, wire, len(rows))
        expected = {
            "original": (19, 64, 64),
            "remove": (18, 48, 32),
            "weaker": (18, 64, 40),
        }
        need(
            (edges, values["distinct_among_64"], values["identified"])
            == expected[label],
            "history counts",
        )
        if label == "remove":
            need(traces[64] == traces[96], "missing duplicate")
        if label == "weaker":
            bit = 2 - MODES.index(mode)
            need(traces[bit] == traces[64 + bit], "missing echo collision")
        scores[label] = values
    return scores


def inputs(mode):
    raw = archive.read(mode)
    source = raw["post.v"]
    entries = check.sites(source)
    base, _ = check.fixture(mode, entries, raw["serial.bin"])
    probe = simulate.probe((HERE.parent / "pins_tb.sv").read_bytes(), entries)
    need(base == probe, "changed probe")
    inputs = {"post.v": source, "pins_tb.sv": probe}
    for label, rows in cases().items():
        wire = check.history(mode, rows)[2]
        stream = program.sequence(mode, program.encode(mode, rows))
        need(
            b"".join(t + a + s + r for _, t, a, s, r, _ in stream) == wire, "transport"
        )
        _, pattern = check.fixture(mode, entries, wire)
        inputs[label + ".txt"] = pattern
    return inputs


def observed(mode, label, blob):
    lines = blob.decode("ascii").splitlines()
    need(
        len(lines) == 63 and lines[62] == "- pins_tb.sv:260: Verilog $finish",
        "Verilator completion",
    )
    need(
        lines[60:62]
        == ["CAUGHT 17 reset edges", "PASS 20 bursts, 40 frames, idle fault and reset"],
        "fault support",
    )
    pred = check.history(mode, cases()[label])
    words = []
    for j in range(20):
        for k in (0, 1):
            i = 74 * j + 37 * k
            need(
                lines[3 * j + k]
                == "FRAME "
                + pred[2][i : i + 8].hex()
                + " "
                + pred[2][i + 8 : i + 37].hex(),
                "transport",
            )
        held = re.fullmatch("HELD ([0-9a-f]{36})", lines[3 * j + 2])
        need(held is not None, "bank sample")
        words.append(int(held[1], 16))
    actual = ["".join(str((x >> j) & 1) for x in words) for j in range(144)]
    need(Counter(actual) == Counter(pred[0]), "wrong control or state")
    # Positions were fixed solely by the original input. Test them without
    # allowing a remapping to the new histories.
    locations = check.record(mode, archive.STORE / mode)[0]
    for r in locations:
        bit = r["address"] * 8 + r["bit"]
        need(actual[r["index"]] == pred[0][bit], "moved storage site")
    if label == "original":
        primary = (archive.STORE / mode / "observe.log").read_text().splitlines()
        need(lines[:62] == primary[:62], "changed baseline")
    return {**compare(mode)[label], "netlist": check.DECODED[mode], "trace": sha(blob)}


def run(mode, root):
    folder = root / mode
    expected = inputs(mode)
    folder.mkdir(exist_ok=False, parents=True)
    for k, body in expected.items():
        (folder / k).write_bytes(body)
    with tempfile.TemporaryDirectory(
        prefix="site-", ignore_cleanup_errors=True
    ) as objects:
        need(all(not c.isspace() for c in objects), "space in object paths")
        env = {**os.environ, "TMPDIR": objects}
        with (folder / "build.log").open("xb") as log:
            subprocess.run(
                [
                    "verilator",
                    "--binary",
                    "--timing",
                    "--sched-zero-delay",
                    "-j",
                    "1",
                    "--top-module",
                    "tb_pins",
                    "--Mdir",
                    objects,
                    "--output-split",
                    "8000",
                    "--output-split-cfuncs",
                    "400",
                    "-CFLAGS",
                    "-O1",
                    "-Wno-fatal",
                    "-Wno-TIMESCALEMOD",
                    "post.v",
                    "pins_tb.sv",
                ],
                cwd=folder,
                check=True,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=10800,
                env=env,
            )
        print(mode, "compiled", flush=True)
        for label in cases():
            path = folder / (label + ".log")
            with path.open("xb") as log:
                subprocess.run(
                    [str(Path(objects) / "Vtb_pins"), f"+vectors={label}.txt"],
                    cwd=folder,
                    check=True,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    timeout=10800,
                    env=env,
                )
            body = b"".join(path.read_bytes().splitlines(keepends=True)[:63])
            print(mode, label, observed(mode, label, body), flush=True)


def content(root):
    files = {}
    summary = {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "programs": cases(),
    }
    for mode in MODES:
        summary[mode] = {}
        folder = root / mode
        if root != STORE:
            for k, expected in inputs(mode).items():
                need((folder / k).read_bytes() == expected, "changed input")
        for label in cases():
            key = f"{mode}/{label}.txt"
            if root == STORE:
                raw = (root / key).read_bytes()
            else:
                log = (folder / (label + ".log")).read_bytes()
                raw = b"".join(log.splitlines(keepends=True)[:63])
                need(
                    all(x.startswith(b"- ") for x in log[len(raw) :].splitlines()),
                    "non-report trailer",
                )
            files[key] = raw
            summary[mode][label] = observed(mode, label, raw)
    files["summary.json"] = formatted(summary)
    return files


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--run", nargs=2, metavar=("IMAGE", "FOLDER"))
    action.add_argument("--record", type=Path)
    action.add_argument("--compare", type=Path)
    action.add_argument("--logical", action="store_true")
    args = cli.parse_args()
    if args.run:
        mode, dest = args.run
        need(mode in MODES, "configuration")
        run(mode, Path(dest))
        return
    if args.logical:
        for mode in MODES:
            print(mode, compare(mode))
        return
    if args.record:
        data = content(args.record)
        STORE.mkdir(exist_ok=False)
        for mode in MODES:
            (STORE / mode).mkdir()
        for k, b in data.items():
            (STORE / k).write_bytes(b)
    saved = content(STORE)
    need(saved["summary.json"] == (STORE / "summary.json").read_bytes(), "summary")
    if args.compare:
        need(saved == content(args.compare), "simulation changed")
    print("Six simulations checked", sha(saved["summary.json"]), "HOLD")


if __name__ == "__main__":
    main()
