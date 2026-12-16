"""Drive a prequalified stopped-clock adapter. No device access on import."""

from . import fourway as fw


def states(mode, request):
    a, _, edges, mask, _, _ = fw.decode(mode, request)
    fw.check(edges == 2, "two-pulse trial required")
    values = [fw.before(mode, request)]
    for _ in range(3):
        values.append(fw.step(mode, values[-1], a, mask))
    return values


def execute(adapter, mode, request, period_ps, append):
    """Record a complete preflight and two stopped reads around one independent trace."""
    target = states(mode, request)
    a, _, _, mask, _, _ = fw.decode(mode, request)
    command = 32 + mask
    pre = fw.commands(mode, request)[:-2]
    fw.check(
        type(period_ps) is int and period_ps > 0 and callable(append),
        "capture configuration",
    )

    def read(tag):
        result = [adapter.read(i) for i in range(16)]
        append(tag, result.copy())
        fw.check(all(type(z) is int and 0 <= z <= 255 for z in result), "not a byte")
        return result

    def verify(tag, steps):
        first = read(tag)
        second = read(tag + "_repeat")
        fw.check(first == second == target[steps], "preflight " + tag)

    def reset(tag):
        adapter.slow(False, 0, 0)
        for op, value in pre:
            adapter.slow(True, op, value)
        verify(tag, 0)

    try:
        fw.check(adapter.begin() == "ready_low", "expected stopped clock")
        for n in (1, 2, 3):
            trial = "slow" + str(n)
            reset(trial + "_start")
            for _ in range(n):
                adapter.slow(True, command, a)
            verify(trial, n)
        reset("start")
        append("trace", adapter.pair(command, a, period_ps))
        first = read("capture")
        second = read("capture_repeat")
        fw.check(first == second, "scan disagreement")
        errors = [
            j for j, (x, y) in enumerate(zip(first, target[2], strict=True)) if x != y
        ]
        for j in errors:
            fw.check(
                6 <= j <= 13 and (mask >> fw.POSITIONS[mode][j - 6]) & 1,
                "reference or disabled-state fault",
            )
        return {"same": True, "controls": True, "mismatch": errors}
    finally:
        fw.check(adapter.isolate() == "isolated", "cannot confirm isolation")
