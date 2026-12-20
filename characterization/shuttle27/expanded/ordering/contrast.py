"""Check that the schedule experiment changed only the permitted input pins."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, require

from .. import challenge
from . import project, reader
from . import simulation as sim


def expected_rows(study):
    for pass_id, label in enumerate(project.STUDIES[study]):
        if study == "panel":
            slots = range(6 if label.endswith("_swap") else 0, 8)
        else:
            slots = range(2)
        for j in slots:
            for i in range(48):
                yield pass_id, label, j, i


def compare(study, shots):
    # Use the original panel program. Strip control addresses agree with
    # those of a two-lane block, with all four private words present.
    commands, _ = challenge.generate()
    baseline = {}
    for line in commands.splitlines():
        slot, i, *action = map(int, line.split())
        baseline.setdefault((slot, i), []).append(tuple(action[:-1]))
    lines = iter(shots.splitlines())
    counts = {}
    for k, label, j, i in expected_rows(study):
        require(
            tuple(map(int, next(lines).split())) == (k, j, i, 0),
            "extra query or invalid header",
        )
        before = baseline[j if study == "panel" else 0, i]
        for step, row in enumerate(before):
            after = tuple(map(int, next(lines).split()))
            if step != 6:
                require(row == after, "unexpected timing, data, mask or opcode change")
                continue
            n = 4 * len(reader.INFO[study][1][j])
            schedule, _ = reader.program()
            first = schedule["initial"]["index"][i] % n
            new = (
                schedule["solution" if label.startswith("selected") else "initial"][
                    "index"
                ][i]
                % n
            )
            require(
                after == (row[0], row[1], 128 + new, row[3]),
                "unexpected address or private data",
            )
            counts[label, j] = counts.get((label, j), 0) + int(first != new)
    require(next(lines, None) is None, "extra actions")
    return [(*k, v) for k, v in counts.items()]


def pair(folder):
    for study in project.STUDIES:
        root = folder / study
        record = json.loads((root / "receipt.json").read_bytes())
        program = (root / "shots.txt").read_bytes()
        observed = (root / "captures.bin").read_bytes()
        rows = compare(study, program)
        require(
            record["study"] == study
            and record["freeze"] == sim.FORECAST
            and record["inputs"]["shots.txt"] == digest(program)
            and record["outputs"]["captures.bin"] == digest(observed),
            "wrong outputs",
        )
        print(study, "changed addresses", rows)
        print(study, reader.inspect(study, observed))
    original = (folder / "observed.bin").read_bytes()
    require(
        digest(original)
        == "a45d5685197a9920da2a9f0941c9252393428910feeacf1676a4eb93723b5997",
        "wrong baseline",
    )
    rows = (folder / "panel/captures.bin").read_bytes()
    offset = 0
    final = 0
    changes = 0
    for j in range(8):
        size = 54 if j < 6 else 86
        for i in range(48):
            a = original[offset : offset + size]
            b = rows[final + 4 : final + 4 + size]
            require(
                a[size // 2 - 11 : size // 2] == b[size // 2 - 11 : size // 2],
                "control or operand difference",
            )
            changes += sum(x != y for x, y in zip(a, b, strict=True))
            offset += size
            final += size + 4
    require(offset == len(original) == 23808 and final == 25344, "incomplete response")
    print(changes, "final data bytes differ. No timing comparison. HOLD")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    pair(cli.parse_args().folder)
