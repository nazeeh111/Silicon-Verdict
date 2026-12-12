"""Portable one-tile controller. Call run with a qualified, single-owner adapter.

This file imports no GPIO libraries. A command transaction must complete before
return. The adapter holds enable, reset and A[7:1] during the burst. It is
responsible for instrument and device limits, calibration and safe isolation.
"""


def run(adapter, vector, lead_ps):
    if (
        type(vector) not in (tuple, list)
        or len(vector) != 4
        or any(type(n) is not int or not 0 <= n <= 255 for n in vector)
        or type(lead_ps) is not int
    ):
        raise ValueError("four bytes and an integer signed lead required")
    a, b, c, d = vector
    if a ^ c != 1 or b != d:
        raise ValueError("only A bit zero may change")
    try:
        if adapter.begin() != "ready_low":
            raise RuntimeError("require exclusive control and clock idle low")
        adapter.slow(False, 0, 0)
        adapter.slow(True, 31, b)
        adapter.slow(True, 48, a)
        before = [adapter.read(k) for k in range(16)]
        if any(type(x) is not int for x in before) or before != [b] * 15 + [160]:
            raise RuntimeError("preload or pulse monitor failed")
        # Hold command 0x2f. Cross UI0 (from a to c) and issue exactly one
        # rising edge plus its return low. The signed lead is t_clk - t_UI0.
        samples = adapter.capture(47, a, c, lead_ps)
        after = [adapter.read(k) for k in range(16)]
        again = [adapter.read(k) for k in range(16)]
        return dict(
            vector=list(vector), before=before, after=after, again=again
        ), samples
    finally:
        if adapter.isolate() != "isolated":
            raise RuntimeError("isolation not confirmed")
