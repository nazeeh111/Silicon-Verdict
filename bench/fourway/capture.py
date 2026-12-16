"""Run the stopped-clock driver and independently check full-state scans."""

import sys

from firmware import fourway as fw
from firmware import one_tile

from ..model import byte_array, require
from ..recording import Recorder
from . import analysis, plan


def template(layout):
    for k in range(1, 4):
        for tag in (f"slow{k}_start", f"slow{k}"):
            yield tag, 0 if tag.endswith("start") else k
            yield tag + "_repeat", 0 if tag.endswith("start") else k
    yield from (
        ("start", 0),
        ("start_repeat", 0),
        ("trace", None),
        ("capture", 2),
        ("capture_repeat", 2),
    )


def command(mode, arm, mask):
    return fw.packet(mode, 0, arm["a"], arm["b"], 2, mask)


def transact(adapter, layout, inputs, period, sink):
    return one_tile.execute(adapter, layout, command(layout, *inputs), period, sink)


def expected(mode, arm, mask, n):
    # Closed form. The firmware instead uses sequential updates.
    a, b = arm["a"], arm["b"]
    if n == 0:
        return [b] * 15 + [160]
    flip = int(mode == "exchange4")
    roles = (0, 1, 1, 0, 2, 3, 3, 2)
    q = (25**n * b + 21 * a * sum(25**p for p in range(n))) % 256
    xor = b ^ (a if n % 2 else 0)
    ring = b | ((255 - b) << 8)
    fwd = ((ring << n) | (ring >> (16 - n))) & 255
    rev = ((ring >> n) | (ring << (16 - n))) & 255
    controls = [a, xor, fwd, rev, 255 - b if n % 2 else b, 255 - a]
    words = [q if mask >> (i ^ flip) & 1 else b for i in roles]
    return [*controls, *words, xor, 159 + (1 << n)]


def measure(f, event, scans):
    if event[0] in ("before", "after"):
        require(scans == [], "unexpected reference reads")
        return [], {}
    arm, mask = plan.inputs(f, event)
    mode = f["layout"]
    for (tag, n), (key, observed) in zip(template(mode), scans, strict=True):
        require(tag == key, "read order")
        if tag == "trace":
            require(observed is None, "trace marker")
            continue
        require(byte_array(observed, 16), "state")
        if not key.startswith("capture"):
            require(observed == expected(mode, arm, mask, n), "preflight state")
    first = scans[-2][1]
    require(first == scans[-1][1], "duplicate scan disagreement")
    need = expected(mode, arm, mask, 2)
    errors = [j for j, (x, y) in enumerate(zip(first, need, strict=True)) if x != y]
    require(
        all(6 <= i < 14 and mask >> fw.POSITIONS[mode][i - 6] & 1 for i in errors),
        "unexpected control or disabled state",
    )
    require(event[0] == "sample" or not errors, "guard or rail trial failed")
    bit = [i for i in errors if (first[i] ^ need[i]) & (1 << arm["bit"])]
    return errors, {
        "bit": bit,
        "byte": errors,
        "collateral": [k for k in errors if k not in bit],
        "captured": first[6:14],
        "expected": need[6:14],
    }


def commands(f, pin):
    for i, event in enumerate(plan.sequence(f)):
        row = {"event": event, "index": i, "plan": pin, "authorizes_operation": False}
        if event[0] not in ("before", "after"):
            tx = command(f["layout"], *plan.inputs(f, event))
            row["packet"] = tx.hex()
            row["fresh_two_edge_program"] = fw.commands(f["layout"], tx)
            row["scan_order"] = [t for t, _ in template(f["layout"])]
        yield row


_handler = Recorder(plan, sys.modules[__name__], analysis)
collect = _handler.collect
replay = _handler.replay
