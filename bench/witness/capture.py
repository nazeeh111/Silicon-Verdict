"""Check a complete scan with a private monitor write, without altering the driver."""

import sys

from firmware import fourway, one_tile

from ..fourway import capture as plain
from ..model import byte_array, require
from ..recording import Recorder
from . import plan, score

template = plain.template
RING = (1, 0, 128, 192)


def command(mode, arm, mask):
    return fourway.packet(mode, 0, arm["a"], arm["b"], 2, mask, 3, 1)


def instructions(f, pin):
    for index, event in enumerate(plan.sequence(f)):
        item = {
            "index": index,
            "event": event,
            "plan": pin,
            "policy": plan.POLICY,
            "authorizes_operation": False,
        }
        if event[0] not in ("before", "after"):
            mode = f["layout"]
            tx = command(mode, *plan.inputs(f, event))
            actions = fourway.commands(mode, tx)
            require(actions[1] == (19, 1), "missing monitor write")
            item.update(
                packet=tx.hex(),
                reset_then_commands=actions,
                scan_order=[k for k, _ in template(mode)],
            )
        yield item


def transact(adapter, layout, inputs, period, sink):
    return one_tile.execute(adapter, layout, command(layout, *inputs), period, sink)


def measure(f, event, scans):
    # The original scoreboard is independent of the sequential firmware.
    # Verify the private byte first, then project it out in a separate copy
    # so the same 15 other bytes receive all original checks. Never edit raw.
    if event[0] in ("before", "after"):
        return plain.measure(f, event, scans)
    field, mask = plan.inputs(f, event)
    normalized = []
    for (name, n), (key, response) in zip(template(f["layout"]), scans, strict=True):
        require(key == name, "private sequence")
        if key == "trace":
            require(response is None, "missing trace marker")
            normalized.append([key, None])
            continue
        require(
            byte_array(response, 16) and response[3] == RING[n],
            "private control mismatch",
        )
        copy = response.copy()
        copy[3] = plain.expected(f["layout"], field, mask, n)[3]
        normalized.append([key, copy])
    return plain.measure(f, event, normalized)


handler = Recorder(plan, sys.modules[__name__], score)
collect = handler.collect
replay = handler.replay
