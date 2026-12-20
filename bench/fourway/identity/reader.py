"""Compile standard packets and check each of the 256 stopped bytes per trial."""

import json
from functools import lru_cache
from pathlib import Path

from characterization.shuttle27.space import slots
from firmware import fourway as fw
from firmware import one_tile
from manufacturing.records import digest, require

from .. import capture, wires
from . import signatures as sig

SCHEDULE = "66a01926f88459a84d17622c2b23993311d141d03e4bf74dd2e785b894918f34"
MODES = ("four", "exchange4")
ROLES = ((0, 1, 1, 0, 2, 3, 3, 2), (1, 0, 0, 1, 3, 2, 2, 3))
SHIFTS = (0, 1, 0, 2, 0, 3, 0, 2)
A = 205
B = 2


@lru_cache(maxsize=1)
def masks():
    data = (sig.HERE / "schedule.json").read_bytes()
    require(
        digest(data) == SCHEDULE
        and digest((sig.HERE / "plan.md").read_bytes()) == sig.PLAN,
        "different challenge",
    )
    return (15, *json.loads(data)["reader"]["masks"])


def mode_at(selector, reverse):
    require(type(reverse) is bool and type(selector) is int, "fixture identity")
    sites = {s[-1]: s[2] for s in slots.candidates()}
    require(selector in sites, "unknown selector")
    return MODES[int((sites[selector] == 23) ^ reverse)]


@lru_cache(maxsize=2)
def replies(mode):
    """Compute expected bytes from the recurrence and explicit control values."""
    which = MODES.index(mode)
    data = bytearray()
    controls = (
        [2] * 6,
        [205, 207, 5, 129, 253, 50],
        [205, 2, 11, 64, 2, 50],
        [205, 207, 23, 160, 253, 50],
    )
    for mask in masks():
        for n in SHIFTS:
            q = (25**n * B + 21 * A * sum(25**r for r in range(n))) % 256
            state = controls[n].copy()
            state.extend(q if (mask >> role) & 1 else B for role in ROLES[which])
            state.extend((state[1], 159 + (1 << n)))
            data.extend(bytes(state) * 2)
    return bytes(data)


def compile_program(mode):
    """Run the normal firmware against its instrumented, in-memory adapter."""
    stream = []
    reply = bytearray()
    counts = [0] * 5
    arm = {"a": A, "b": B}
    for j, mask in enumerate(masks()):
        adapter = wires.Bus(mode, arm, mask)
        request = fw.packet(mode, j, A, B, 2, mask)
        tags = []
        result = one_tile.execute(
            adapter,
            mode,
            request,
            80000,
            lambda key, _, output=tags: output.append(key),
        )
        require(
            not adapter.live
            and not result["mismatch"]
            and tags == [t for t, n in capture.template(mode)],
            "driver protocol",
        )
        for op, release, cmd, val, expect in adapter.actions:
            stream.append(f"{j} {op} {release} {cmd} {val}\n")
            counts[op] += 1
            if op == 2:
                reply.append(expect)
    require(
        counts == [9, 162, 2304, 9, 9] and replies(mode) == reply,
        "independent stopped bytes",
    )
    return "".join(stream).encode()


def analyze(mode, data):
    """A diagnostic hint never permits a changed byte to pass."""
    require(
        mode in MODES and type(data) is bytes and len(data) == 2304,
        "incomplete observation",
    )
    guesses = []
    for lane in range(6, 14):
        symbols = []
        for k in range(1, 9):
            pos = k * 256 + 224 + lane
            x, y = data[pos], data[pos + 16]
            symbols.append(x if x == y else None)
        guesses.append(sig.decode(masks()[1:], symbols))
    expected = [(sig.NAMES[i], 0, 0) for i in ROLES[MODES.index(mode)]]
    return {
        "exact": data == replies(mode) and guesses == expected,
        "diagnosis": guesses,
    }


def validate(reverse, data):
    require(type(data) is bytes, "raw simulator file required")
    sites = slots.candidates()
    require(len(data) == len(sites) * 2304, "truncated or extra site")
    outputs = {}
    for i, (_, _, mux, block, selector) in enumerate(sites):
        observed = data[i * 2304 : (i + 1) * 2304]
        wanted = mode_at(selector, reverse)
        other = mode_at(selector, not reverse)
        verdict = analyze(wanted, observed)
        require(verdict["exact"], "identity or control mismatch at " + str(selector))
        require(
            not analyze(other, observed)["exact"]
            and observed[:256] == replies(other)[:256],
            "wrong role control",
        )
        outputs[str(selector)] = {
            "mux": mux,
            "block": block,
            "assignment": wanted,
            "response": digest(observed),
            "reference": digest(observed[:256]),
            "labels": [item[0] for item in verdict["diagnosis"]],
        }
    return outputs


def contract():
    stimulus = compile_program("four")
    require(
        compile_program("exchange4") == stimulus, "assignment-specific pin stimulus"
    )
    a, b = map(replies, MODES)
    require(a[:256] == b[:256] and a[256:] != b[256:], "selectivity")
    return stimulus, {
        "program": digest(stimulus),
        "masks": list(masks()),
        "expected": {mode: digest(replies(mode)) for mode in MODES},
        "one_site": {
            "packets": 9,
            "actions": len(stimulus.splitlines()),
            "bytes": len(a),
            "edges": 180,
        },
        "firmware": digest(Path(one_tile.__file__).read_bytes()),
        "protocol": digest(Path(fw.__file__).read_bytes()),
    }


if __name__ == "__main__":
    print(json.dumps(contract()[1], sort_keys=True, indent=2))
