"""Audit all transmitted trials and the first required stop using raw columns."""

import argparse
import io
import json
import re
from collections import Counter
from pathlib import Path

from ......check import formatted, need, sha
from ..... import wire_check
from ....live import packet, score
from ... import fixed, synthesis
from . import drive


def decode(mode, j, block):
    # Rebuild the 7 command fields, independently expected control replies,
    # reset counter, circular shift register and terminal payload check.
    x = drive.INPUTS[j // 3]
    a, q = x % 256, x // 256
    n = 1 + j % 3
    require = wire_check.protected
    need(len(block) == 296, "transaction extent")
    opcodes = ((0, 0, 1), (31, q, 1), (48, 0, 1), (47, a, n))
    edges = sum(4 + i % 3 for i in range(j))
    # Reset advances the phase but clears the count. Only preload, arm
    # and n arithmetic edges contribute to the prior thermometer.
    count = 0 if j == 0 else (1 << (3 + (j - 1) % 3)) - 1
    last = 0 if j == 0 else (1 << (1 + (j - 1) % 3)) - 1
    # Each transaction has four bursts, so its activity mark starts low.
    toggle = 0
    for k, (op, v, width) in enumerate(opcodes):
        for seal in (0, 1):
            pos = 74 * k + 37 * seal
            tx = block[pos : pos + 8]
            rx = block[pos + 8 : pos + 37]
            need(require(tx) and require(rx), "CRC")
            need(
                tx[:7]
                == bytes(
                    [182 + seal, 196 + int(mode == "exchange4"), j, op, v, width, 211]
                ),
                "request",
            )
            was = wire_check.counter(edges)
            previous = count + toggle
            if seal:
                edges += width
                toggle ^= 128
                count = 0 if k == 0 else ((count + 1) << width) - 1
                last = (1 << width) - 1
            ack = bytes(
                [
                    was,
                    wire_check.counter(edges),
                    previous,
                    count + toggle,
                    (80 if seal else 160) + last,
                ]
            )
            need(rx[:12] == bytes([107]) + tx[:6] + ack, "phase, count or command echo")
            observed = rx[12:28]
            if not seal:
                need(observed == bytes(16), "arm")
            elif k < 3:
                need(
                    observed
                    == bytes([0 if not k else q] * 15 + [168 if k == 1 else 160]),
                    "unhealthy preparation",
                )
    y = q
    l = r = q
    for _ in range(n):
        y = (21 * a + 25 * y) & 255
        l = (l * 2) % 256 + int(l < 128)
        r = r // 2 + 128 * int(not r % 2)
    odd = n % 2
    expected = bytes(
        [
            a,
            q ^ (a * odd),
            l,
            r,
            q ^ (255 * odd),
            255 - a,
            *([y] * 8),
            q ^ (a * odd),
            159 + (1 << n),
        ]
    )
    ctrl = observed[:6] != expected[:6] or observed[14:] != expected[14:]
    arith = observed[6:14] != expected[6:14]
    return observed, (
        "both"
        if ctrl and arith
        else "control"
        if ctrl
        else "arithmetic"
        if arith
        else "pass"
    )


def archive(name):
    index = drive.IMAGES.index(name)
    folder, _, _ = fixed.FOLDERS[index]
    header = json.loads((folder / "index.json").read_bytes())
    signatures = []
    assignments = {}
    lookup = {}
    for i, (l, r, *row) in enumerate(header["rows"]):
        if index < 2 and i == 42:
            continue
        k = lookup.setdefault(tuple(row[:8]), len(lookup))
        signatures.append((l, r))
        assignments[l, r] = k
    rows = fixed.data(index)
    need(
        len(lookup) == len(rows) and len(assignments) == len(signatures),
        "class mapping",
    )
    return signatures, assignments, rows


def replay(name, doc):
    meta, wire, logs, ends = doc
    mode, sites, _ = drive.image_spec(name)
    keys = meta["tools"]
    need(
        set(keys) == {"verilator", "compiler_log", "compiled_test"}
        and all(re.fullmatch(r"[0-9a-f]{64}", v) for v in keys.values()),
        "compiler inventory",
    )
    need(
        meta == drive.receipt(name, keys, wire, logs, ends, drive.fixture(name)),
        "incorrect simulation receipt",
    )
    pairs, which, functions = archive(name)
    need(pairs == drive.model.population(sites), "label inventory")
    stats = Counter()
    classes = set()
    examples = {}
    first = last = 0
    results = []
    for i, (pair, line) in enumerate(zip(pairs, ends.splitlines(), strict=True)):
        k, a, b, n, stop, cut, status = map(int, line.split(b","))
        need(
            (k, a, b, status) == (i, *pair, 0)
            and 1 <= n <= 9
            and stop == first + n * 296
            and last < cut <= len(logs),
            "record boundary",
        )
        score.log_check(logs[last:cut], a, b, n)
        raw = wire[first:stop]
        group = which[pair]
        classes.add(group)
        states = []
        for j in range(n):
            obs, category = decode(mode, j, raw[296 * j : 296 * (j + 1)])
            states.append(category)
            x = drive.INPUTS[j // 3]
            for _ in range(j % 3):
                x = x % 256 + 256 * ((21 * (x % 256) + 25 * (x // 256)) % 256)
            expected = bytes(field[x] for field in functions[group])
            if expected != obs[6:14]:
                stats["projection_errors"] += 1
                examples.setdefault(
                    "discordance", [i, j, expected.hex(), obs[6:14].hex()]
                )
        need(
            all(t == "pass" for t in states[:-1]) and (n == 9 or states[-1] != "pass"),
            "late or early termination",
        )
        # Replay the actual firmware after decoding all raw witness fields.
        seq = iter([raw[j : j + 296] for j in range(0, len(raw), 296)])
        checked = io.BytesIO()
        need(
            drive.play(mode, lambda _, stream=seq: next(stream), checked) == n
            and checked.getvalue() == raw,
            "firmware mismatch",
        )
        classification = states[-1]
        stats.update(
            paths=1,
            transactions=n,
            healthy_group=group == 0,
            control_on_healthy=group == 0 and classification in ("control", "both"),
            accepted_changed=group != 0 and classification == "pass",
            accepted_nonzero=i != 0 and classification == "pass",
            projection_errors=0,
        )
        stats[classification] += 1
        stats["stopped_at_" + str(n)] += int(classification != "pass")
        examples.setdefault(classification, [i, group, n])
        if group == 0 and classification != "pass":
            examples.setdefault("healthy_arithmetic_rejected", [i, a, b, n])
        results.append((i, a, b, group, n, classification))
        first, last = stop, cut
    need(
        len(classes) == len(functions) and first == len(wire) and last == len(logs),
        "missing observations",
    )
    return {
        "image": name,
        "classes": len(classes),
        "counts": dict(stats),
        "examples": examples,
        "path_summary": sha(formatted(results)),
        "wire": sha(wire),
        "physical": False,
        "decision": "HOLD",
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name", choices=drive.IMAGES)
    ap.add_argument("root", type=Path)
    ap.add_argument("--emit", action="store_true")
    args = ap.parse_args()
    data = (args.root / "precheck.xz").read_bytes()
    doc = packet.decode(data)
    result = replay(args.name, doc)
    synthesis.put(args.root, "summary.json", formatted(result))
    print(formatted(result).decode("ascii"), flush=True)
    if args.emit:
        for part in packet.notices(data):
            print(part.replace("TreePins ", "SlowPins ", 1), flush=True)
