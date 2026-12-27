"""Concrete pre/post states and a conservative carry-only transition model."""

from functools import lru_cache

from asic.carryline.proof import formula
from characterization.exercise.model import expression
from manufacturing.records import require

from . import count

X = 2


class Logic:
    """Two means either 0 or 1. No sharing of choices across occurrences."""

    @staticmethod
    def gate(operator, a, b):
        require(a in (0, 1, X) and b in (0, 1, X), "unknown rail")
        if operator == "&":
            if 0 in (a, b):
                return 0
            return X if X in (a, b) else 1
        if operator == "|":
            if 1 in (a, b):
                return 1
            return X if X in (a, b) else 0
        require(operator == "^", "unsupported Boolean operator")
        return X if X in (a, b) else a ^ b


def launch(a, x, y, c, setting):
    """Canonical register numbering of the 64-bit projection."""
    state = {i: 0 for i in (*range(64), *range(256, 334))}
    for base, value, width in (
        (0, x, 32),
        (32, y, 32),
        (256, a, 32),
        (290, setting, 8),
    ):
        for j in range(width):
            state[base + j] = (value >> j) & 1
    state[288] = c
    state[330] = 1
    return state


def evaluate(net, state, *, command=0xC1, payload=0xAD, reset_n=1):
    require(set(state) == set(net.state), "state coverage")
    constants = {"clk": 0, "ena": 1, "rst_n": reset_n}
    for word, value in (("ui", payload), ("uio", command)):
        constants.update({f"{word}_in[{j}]": (value >> j) & 1 for j in range(8)})
    busy = set()

    @lru_cache(None)
    def value(signal):
        if signal in constants:
            return constants[signal]
        n = net.drivers[signal]
        if n in net.registers:
            return state[net.registers[n][0]]
        require(n not in busy, "combinational cycle")
        busy.add(n)
        out = net.out[n]
        pins = {k: value(w) for k, w in net.pins[n].items() if k != out}
        result = formula(Logic, expression(net.kind[n], out), pins)
        busy.remove(n)
        return result

    def read(name):
        n, p = name.split("/")
        return value(net.pins[n][p])

    return read


def first_edge(net, state):
    """Verify the entire 142-bit update, including ignored and held state."""
    pre = evaluate(net, state)
    result = state.copy()
    result[288] = state[288] ^ (1 - state[296])
    result[289] = state[288]
    result[330] = 0
    result[331] = 1
    for j, n in net.state.items():
        require(
            pre(n + "/RESET_B") == 1 and pre(n + "/D") == result[j],
            f"unmatched next state {j}",
        )
    return pre, result


def witness(net, data, spec, shots, cache):
    """Compare simulator ports on both sides of the edge and the complete held trial."""
    c = spec["carry"]
    if spec["branch"] == "original":
        active = shots[0]
    elif spec["branch"] == "selected":
        active = shots[1]
    else:
        active = shots[3]
    require(active[3] == c and not active[-1] & 64, "wrong launch")
    if active not in cache:
        state = launch(*active)
        before, final = first_edge(net, state)
        ctl = state.copy()
        ctl[296] = 1
        before_hold, fixed = first_edge(net, ctl)
        mid = final.copy()
        mid[288] = c
        hazard = mid.copy()
        hazard[288] = X
        epochs = (
            before,
            evaluate(net, final),
            before_hold,
            evaluate(net, fixed),
            evaluate(net, mid),
            evaluate(net, hazard),
        )
        cache[active] = tuple({p: fn(p) for p in data["ports"]} for fn in epochs)
    before, after, prehold, held, old, free = cache[active]
    first, last, held_end = count.levels(data, spec)
    prior = data["samples"][spec["held"]][: len(data["ports"])]
    held_start = dict(zip(data["ports"], map(int, prior[::-1]), strict=True))
    require(
        (before, after, prehold, held) == (first, last, held_start, held_end),
        "logic disagrees with probed cells",
    )
    # The source has already switched before signals cross the isolation
    # inputs. Only the downstream cone uses the old-carry counterfactual.
    different = sorted(p for p in data["ports"] if old[p] != held[p])
    stuck = [n for n, v in spec["path"] if (old[n], after[n]) != (v, 1 - v)]
    unknown = [n for n in spec["side"] if free[n] == X]
    require(
        all(free[p] == X or free[p] == old[p] == after[p] for p in data["ports"]),
        "unsafe rail classification",
    )
    strict = count.trace(spec, held, after)["strict"]
    return {
        "branch": spec["branch"],
        "corner": spec["corner"],
        "carry": c,
        "lane": spec["lane"],
        "held_equivalent": not different,
        "held_difference": different,
        "wrong_transitions": stuck,
        "unresolved_sides": unknown,
        "logic_pass": not (different or stuck or unknown),
        "paired_strict": strict,
        "matches_target": spec["preload"] == spec["initial"],
    }
