"""An extra passive probe at ARM on the original 19-edge program.

The controller columns are excluded from the logic that labels bank state.
Only use them to test a proposed boundary for an arithmetic transition.
"""

import re
from collections import Counter

from .check import HERE, formatted, need, sha

EXTENSION = "c3d6bee01a40f3d336f15c34d79d059ddd72306a9f6a233222bdcdc293bd0728"
DISPLAY = b'$display("FRAME %016h %058h",message,received);'


def controls(text):
    """Find CLK registers used by any burst FF, without knowing the map."""
    need(sha((HERE / "extension.md").read_bytes()) == EXTENSION, "protocol")
    leaves = {}
    next_nets = {}
    needed = set()
    for line in text.splitlines():
        if "always @(" in line:
            control, result = line.split(" if (")
            target, expr = result.split(" <= ")
            cond, q = target.split(") ")
            if "posedge BURST" in control:
                needed.update(re.findall(r"\bn\d+\b", cond + " " + expr))
            else:
                need("posedge CLK" in control, "clock")
                x, y, slot = map(int, control.split()[2:5])
                leaves[q] = (x, y, slot, q)
        elif "assign " in line:
            dest, expr = line.split("assign ")[1].split("=")
            next_nets[dest.strip()] = re.findall(r"\bn\d+\b", expr)
    stack = list(needed)
    while stack:
        for source in next_nets.get(stack.pop(), ()):
            if source not in needed:
                stack.append(source)
                needed.add(source)
    entries = sorted(leaves[name] for name in needed if name in leaves)
    need(len(entries) == 22 and len({row[:3] for row in entries}) == 22, "CLK inputs")
    return entries


def insert(fixture, entries):
    bits = b",\n".join(
        b"                dut." + row[-1].encode("ascii") for row in reversed(entries)
    )
    need(fixture.count(DISPLAY) == 1, "ARM probe anchor")
    extra = (
        b'\n            if(armed) $display("ARM %06h",{\n' + bits + b"\n            });"
    )
    return fixture.replace(DISPLAY, DISPLAY + extra)


def split(text):
    lines = text.splitlines(keepends=True)
    need(len(lines) == 83 and lines[-1].endswith("\n"), "control log size")
    words = bytearray()
    original = []
    for i, line in enumerate(lines):
        if i < 80 and i % 4 == 1:
            m = re.fullmatch("ARM ([0-3][0-9a-f]{5})\n", line)
            need(m is not None, "unknown or missing ARM probe")
            words.extend(bytes.fromhex(m[1])[::-1])
        else:
            original.append(line)
    return "".join(original), bytes(words)


def label(entries, values, wire):
    """Map by equality only. Six low values coincide over the active domain."""
    need(
        len(entries) == 22 and len(wire) == 1480 and len(values) == 60, "ARM dimensions"
    )
    expected = {}
    for name, pos, width in (("cmd", 3, 6), ("a", 4, 8)):
        for bit in range(width):
            expected[f"{name}{bit}"] = "".join(
                str((v >> bit) & 1) for v in wire[pos::74]
            )
    expected.update(armed="1" * 20, token="10" * 10, zero="0" * 20)
    need(len(set(expected.values())) == len(expected), "boundary collision")
    names = {col: name for name, col in expected.items()}
    rows = []
    for i, (x, y, slot, name) in enumerate(entries):
        word = "".join(str((v >> (i % 8)) & 1) for v in values[i // 8 :: 3])
        rows.append(
            {
                "q": name,
                "x": x,
                "y": y,
                "slot": slot,
                "history": word,
                "signal": names.get(word, "unknown"),
            }
        )
    return rows


def validate_labels(rows):
    names = ["armed", "token"] + ["zero"] * 6
    names += [f"a{j}" for j in range(8)] + [f"cmd{j}" for j in range(6)]
    need(
        Counter(r["signal"] for r in rows) == Counter(names),
        "unresolved active control",
    )
    need(len({r["q"] for r in rows}) == len(rows), "repeated control")
    return {row["q"]: row["signal"] for row in rows}


def receipt(entries, values):
    return {"arm": sha(values), "clk": sha(formatted(entries)), "extension": EXTENSION}


def inspect(mode, raw):
    """Reconstruct the original test and check every line for the passive variant."""
    from . import check

    text = raw["post.v"].decode("ascii")
    need(sha(raw["post.v"]) == check.DECODED[mode], "changed logic")
    entries = controls(text)
    wire = raw["serial.bin"]
    original, values = split(raw["observe.log"].decode("ascii"))
    need(values == raw["arm.bin"], "controller transcript")
    pins = check.sites(raw["post.v"])
    probe, stim = check.fixture(mode, pins, wire)
    extra = insert(probe, entries)
    finish = ": $finish called at 133175398728 (1ps)\n"
    before = "pins_tb.sv:260" + finish
    after = "pins_tb.sv:284" + finish
    need(
        original.endswith(after) and extra.count(b"\n") - probe.count(b"\n") == 24,
        "changed termination",
    )
    original = original.removesuffix(after) + before
    reduced = {**raw, "observe.log": original.encode("ascii")}
    del reduced["arm.bin"]

    import json

    report = json.loads(raw["run.json"])
    need(
        raw["run.json"] == formatted(report) and report["fixture"] == sha(extra),
        "fixture",
    )
    for k, v in receipt(entries, values).items():
        need(report.pop(k, None) == v, "controller receipt")
    report["fixture"] = sha(probe)
    reduced["run.json"] = formatted(report)
    mapping = check.inspect(mode, reduced)[0]
    columns = label(entries, values, wire)
    return columns, mapping, reduced, extra, stim


def check_fresh(mode, folder):
    from . import check

    raw = {
        k: (folder / k).read_bytes()
        for k in (
            "serial.bin",
            "held.bin",
            "observe.log",
            "post.v",
            "arm.bin",
            "run.json",
        )
    }
    columns, mapping, reduced, extra, stim = inspect(mode, raw)
    need(
        sha((folder / "image.bin").read_bytes()) == check.PARTS[mode]
        and (folder / "image.bin").read_bytes()
        == (folder / "repacked.bin").read_bytes()
        and (folder / "pins_tb.sv").read_bytes() == extra
        and (folder / "pins.txt").read_bytes() == stim,
        "changed ARM inputs, instrument or repack",
    )
    if (HERE / "records").exists():
        other, original = check.record(mode, HERE / "records" / mode)
        need(
            original == reduced and other == mapping,
            "changed pin or storage observation",
        )
    return columns, raw


def main():
    import argparse
    from pathlib import Path

    from .check import MODES

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=MODES)
    cli.add_argument("folder", type=Path)
    args = cli.parse_args()
    columns, raw = check_fresh(args.mode, args.folder)
    print(args.mode, sha(raw["arm.bin"]), Counter(r["signal"] for r in columns))
    validate_labels(columns)
    print("ARM and SEAL transcript checked. Conditional labels only. HOLD")


if __name__ == "__main__":
    main()
