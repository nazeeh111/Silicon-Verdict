"""Glue between the bound program, stopped driver, independent checker and event log."""

import sys

from firmware import stopped

from ..model import require
from ..recording import Recorder
from . import analysis, model, plan


def transact(adapter, layout, inputs, period, sink):
    result = stopped.execute(adapter, layout, model.packet(*inputs), period, sink)
    require(
        result["expected"] == model.expected(layout, *inputs, 2),
        "firmware oracle mismatch",
    )
    return {"same": True, "controls": True, "mismatch": result["errors"]}


def template(layout):
    return list(model.template())


def measure(f, event, scans):
    if event[0] in ("before", "after"):
        require(scans == [], "unexpected reference reads")
        return [], {}
    outcome = model.compare(
        f["layout"], *plan.inputs(f, event), scans, strict=event[0] != "sample"
    )
    return outcome.pop("mismatch"), outcome


def commands(f, pin):
    """Yield passive bus recipes, with no device handles."""
    for index, event in enumerate(plan.sequence(f)):
        entry = {
            "plan": pin,
            "index": index,
            "event": event,
            "authorizes_operation": False,
        }
        if event[0] not in ("before", "after"):
            arm, enabled = plan.inputs(f, event)
            entry.update(
                enabled=enabled,
                payload=model.packet(arm, enabled).hex(),
                actions=model.exercise(f["layout"], arm, enabled, event[-1]),
            )
        yield entry


_handler = Recorder(plan, sys.modules[__name__], analysis)
collect = _handler.collect
replay = _handler.replay
