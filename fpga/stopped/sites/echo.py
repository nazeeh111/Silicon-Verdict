"""Functional witnesses for the two echo bytes, after signature-only assignment."""

from . import check
from .transition import FULL, A, Q


def expected(op, addr):
    if op == 0:
        return (0,) * 8
    if op in (16 + addr, 31):
        return A
    if 32 <= op <= 47:
        return A if addr == 0 else tuple(v ^ FULL for v in A)
    return Q


def identify(trial):
    from .transition import COMMANDS

    logs = trial.reduced
    n = trial.net
    logical = check.history(trial.mode, check.programs()[1]["new"])[0]
    order = check.sites(trial.source)
    physical = {}
    for i, (*_, name) in enumerate(order):
        word = "".join(
            str(logs["held.bin"][18 * j + i // 8] >> (i % 8) & 1) for j in range(20)
        )
        physical.setdefault(word, []).append(name)
    result = []
    for addr in (0, 5):
        for bit in range(8):
            matches = physical[logical[8 * addr + bit]]
            candidates = []
            for k in matches:
                r = n.regs[k]
                inputs = n.union((r.enable, r.data, r.reset))[1]
                if inputs - {k} - trial.inputs.keys() or any(
                    trial.inputs.get(v) == "token" for v in inputs
                ):
                    continue
                candidates.append(k)
            for op in COMMANDS:
                target = expected(op, addr)[bit]
                candidates = [
                    k for k in candidates if trial.updates(op, {k: Q[bit]})[0] == target
                ]
            check.need(len(candidates) == 1, "unresolved echo")
            dest = candidates[0]
            x, y, slot = n.regs[dest].site
            result.append(
                {
                    "address": addr,
                    "bit": bit,
                    "q": dest,
                    "x": x,
                    "y": y,
                    "slot": slot,
                    "history_candidates": len(matches),
                }
            )
    check.need(
        len(set(trial.regs) | {r["q"] for r in result}) == 80, "reused echo register"
    )
    return result


def assignments(trial, echo):
    return {**trial.anchors, **{r["q"]: Q[r["bit"]] for r in echo}}
