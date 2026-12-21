"""Stimuli shared by the routed readout experiment and the future lab protocol."""

import json
from functools import lru_cache
from struct import pack

from bench.carrytile import protocol, read
from bench.carrytile.preload import design
from firmware import tile_capture
from manufacturing.records import digest, require

from . import check, search

FROZEN = "0e4bd98f74112cb8f4403dac2c86f2c68cfde238"
POLICIES = ("original", "coupled", "applied")


@lru_cache(maxsize=1)
def frozen():
    coded = search.TABLE.read_bytes()
    prior = design.LOCK.read_bytes()
    require(
        digest(coded) == check.WORDS and digest(prior) == check.BYTE, "input tables"
    )
    return json.loads(coded), json.loads(prior)


def operands(index, policy):
    require(
        type(index) is int and 0 <= index < 792 and policy in POLICIES,
        "unknown condition",
    )
    original = protocol.TRIALS[index].operands()
    if policy == "original":
        return original
    table, previous = frozen()
    if policy == "coupled":
        pair = previous["rows"][index // 8]["policies"]["coupled"]
        a, q = pair["a"], pair["q"]
    else:
        a, q = search.stimulus(table, 4 * (index // 4) + 1)
    require(
        a ^ q == original[0] ^ original[1] and (a + q) % 2**32 == sum(original) % 2**32,
        "wrong operands",
    )
    return a, q


def program(index, policy):
    """Reset, load, arm, stop and scan, fire twice, stop and scan."""
    a, q = operands(index, policy)
    steps = list(tile_capture.sequence(protocol.TRIALS[index]))
    for j, byte in enumerate(pack("<II", a, q)):
        steps[3 + j] = steps[3 + j]._replace(data=byte)
    require(len(steps) == 124 and sum(s.edge for s in steps) == 16, "program length")
    return tuple(steps)


def expected(index, policy):
    """Readback oracle based on the immutable original answers and invariant sum."""
    a, q = operands(index, policy)
    pre = pack("<II8xI", q, q, a) + read.truth(index, "omitted")[20:]
    complete = read.truth(index, "complete")
    post = complete[:16] + pack("<I", a) + complete[20:]
    return pre, post


def transactions():
    table, _ = frozen()
    for name in POLICIES:
        for i in range(792):
            mask = table["rows"][str(i)]["union"] if i % 4 == 1 else 0
            yield name, i, mask


def streams():
    steps, masks, command, expected_four = [], [], [], []
    for policy, i, mask in transactions():
        block = program(i, policy)
        steps.extend(s.encode() for s in block)
        masks.append(f"{mask:08x}\n")
        if policy == "applied":
            tokens = (
                bytes(b for s in block[3:14] for b in (s.op, s.data))
                + bytes(tile_capture.FIRE) * 4
            )
            end = expected(i, policy)[1]
            four = (end[:8] + end[16:25] + bytes([2, 212])).hex()
            command.append(f"{i} 15 {tokens.hex()} {four}\n")
            expected_four.append([i, four])
    require(
        len(steps) == 294624 and len(command) == len(expected_four) == 792,
        "driver population",
    )
    return (
        "".join(steps).encode(),
        "".join(masks).encode(),
        "".join(command).encode(),
        expected_four,
    )
