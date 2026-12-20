"""Compile a short distinguishing sequence and compare the existing scripts."""

import argparse
from collections import Counter
from itertools import combinations
from pathlib import Path

from firmware import fourway as fw
from fpga.stopped import protocol as uart
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
REVISION = "1cab99051899a14a9077d47603743b0a8f02d31c"
PLAN = "aaac27f9928c92a4086c067da3814baa599e6536f9277ec87cb770bcb082942e"
OVERRIDE = (6, 7, 10, 11)
MODES = ("four", "exchange4")
TARGETS = tuple(range(48, 112))


def sequence(mode, packets):
    counters = (0, 0, 0)
    for packet in packets:
        for step, state in uart.expected(mode, packet):
            tx = step.request(uart.ARM)
            ack = step.response(uart.ARM, *counters, state)
            seal = step.request(uart.SEAL)
            payload = step.response(uart.SEAL, *counters, state)
            counters = step.counts(*counters)
            # Core bytes 0..14, low four status bits, phase, thermometer, stamp.
            packed = int.from_bytes(state, "little") & ((1 << 124) - 1)
            packed |= (counters[0] << 124) | (counters[1] << 132) | (counters[2] << 139)
            require(0 <= packed < 1 << 144, "register inventory")
            yield step, tx, ack, seal, payload, packed


def vectors(mode, packets):
    codes = [0] * 144
    edges = length = 0
    for step, *_, word in sequence(mode, packets):
        length += 1
        edges += step.count
        for j in range(144):
            codes[j] = (codes[j] << 1) | ((word >> j) & 1)
    return codes, length, edges


def score(mode, packets):
    codes, n, edges = vectors(mode, packets)
    pop = Counter(codes)
    return {
        "transactions": len(packets),
        "commands": n,
        "edges": edges,
        "uart_frames": 2 * n,
        "serial_bytes": 2 * n * (8 + 29),
        "identified": sum(pop[codes[j]] == 1 for j in TARGETS),
        "distinct_among_64": len({codes[j] for j in TARGETS}),
        "distinct_among_144": len(pop),
        "signatures": digest("\n".join(f"{x:0{n}b}" for x in codes).encode("ascii")),
    }


def encode(mode, trials):
    return [fw.packet(mode, j, *row) for j, row in enumerate(trials)]


def forbidden(operands, loads):
    """Output changes of the untouched non-arithmetic bytes."""
    seen = set()
    out = [
        fw.step("four", [b] * 16, a, 0) for a, b in zip(operands, loads, strict=True)
    ]
    for bit in range(8):
        for j in (0, 1, 2, 3, 4, 5, 14):
            seen.add(
                sum(
                    (((row[j] ^ loads[i]) >> bit) & 1) << i for i, row in enumerate(out)
                )
            )
    return seen


def complement(b):
    (a,) = (x for x in range(256) if (21 * x + 25 * b) % 256 == 255 - b)
    return a


def generate(bseq=(15, 15, 51), last=85):
    ys = list(map(complement, bseq))
    excluded = forbidden(ys, bseq)
    best = set(range(8)) - excluded
    for codes in combinations(sorted(best), 4):
        masks = [
            sum(((v >> row) & 1) << j for j, v in enumerate(codes)) for row in range(3)
        ]
        loads = [*bseq, last]
        args = []
        for n, (b, slot) in enumerate(zip(loads, OVERRIDE, strict=True)):
            a = ys[n] if n < 3 else 0
            args.append([a, b, int(n < 3), masks[n] if n < 3 else 0, slot, 255 - b])
        yield args


def compare():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "changed scoring contract")
    trials = next(generate())
    data = {}
    for mode in MODES:
        original = fw.requests(mode)
        masks = (15, 3, 3, 12, 5, 10, 6, 9, 12)
        previous = [[205, 2, k, m] for m in masks for k in (1, 2, 3, 2)]
        rows = {
            "new": encode(mode, trials),
            "no_overrides": [fw.packet(mode, j, *t[:4]) for j, t in enumerate(trials)],
            "nine_masks": encode(mode, previous),
            "existing_52": original,
        }
        data[mode] = {name: score(mode, x) for name, x in rows.items()}
    return {
        "plan": REVISION,
        "steps": trials,
        "modes": data,
        "hardware": False,
        "approved": False,
        "decision": "HOLD",
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    answer = compare()
    raw = formatted(answer)
    print(raw.decode())
    if args.record:
        require(
            all(d["new"]["identified"] == 64 for d in answer["modes"].values()),
            "no certificate",
        )
        with (HERE / "program.json").open("xb") as out:
            out.write(raw)
    if (HERE / "program.json").exists():
        require((HERE / "program.json").read_bytes() == raw, "unexpected selection")
