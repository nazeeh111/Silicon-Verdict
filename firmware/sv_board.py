"""Silicon Verdict, TT MicroPython SDK v3. Importing does not touch the board.

Select the design and check the wiring first. smoke(tt) drives the clock.
serve(tt) releases it for the entire session. See bench/README.md.
"""

import json
try:
    from time import sleep_ms
except ImportError:  # CPython protocol tests
    from time import sleep

    def sleep_ms(delay):
        sleep(delay / 1000)

PROJECT = "tt_um_silicon_verdict"
BROADCAST = -1


def _check(tt):
    if getattr(tt.shuttle.enabled, "name", None) != PROJECT:
        raise ValueError("Check the shuttle and select " + PROJECT)
    if tt.mode_str != "ASIC_RP_CONTROL":
        raise ValueError("Need ASIC_RP_CONTROL with DIP switches off and UIO free")


def _prepare(tt, external):
    _check(tt)
    button = getattr(tt, "manual_project_clock", None)
    if button is not None:
        button.monitoring = False
    tt.clock_project_stop()  # SDK v3 sets the clock pin to input
    if tt.is_auto_clocking:
        raise RuntimeError("clock still running")
    if not external:
        tt.pins.project_clk_driven_by_RP2(True)
        tt.clk(0)
    tt.ui_in.value = 0
    tt.uio_oe_pico.value = 255  # project drives no UIO pins
    tt.uio_in.value = 0
    if int(tt.uio_oe_pico.value) != 255:
        raise RuntimeError("UIO direction")


def _release(tt):
    tt.uio_in.value = 0
    tt.ui_in.value = 0
    tt.uio_oe_pico.value = 0
    tt.clock_project_stop()


def _read(tt, prefix=0, count=16):
    result = []
    for n in range(count):
        tt.uio_in.value = prefix | n
        sleep_ms(1)  # settling time only, never a timed measurement
        result.append(int(tt.uo_out.value))
    return result


def trial(tt, vector, lane, pulse):
    """One reset, six setup edges and one hardware burst of two edges."""
    if len(vector) != 4 or any(type(v) is not int or not 0 <= v < 256 for v in vector):
        raise ValueError("four unsigned bytes required")
    if type(lane) is not int or not -1 <= lane <= 15:
        raise ValueError("lane")
    mask = 16 if lane == BROADCAST else lane

    def edge(step, cmd, value=0):
        tt.ui_in.value = value
        tt.uio_in.value = (cmd << 5) | mask
        sleep_ms(1)
        if tt.is_auto_clocking or tt.clk() != 0:
            raise RuntimeError("expected stopped low clock before pulse")
        pulse(step)
        if tt.clk() != 0:
            raise RuntimeError("clock high after pulse")

    tt.reset_project(True)
    edge(0, 0)
    tt.reset_project(False)
    for i in range(4):
        edge(i + 1, i + 1, vector[i])
    edge(5, 5)
    edge(6, 5)
    before = _read(tt)
    edge(7, 6)  # hold command and both vector registers through launch and sample
    first = _read(tt)
    diag = _read(tt, 7 << 5, 6)
    again = _read(tt)
    tt.uio_in.value = 0
    return {"vector": list(vector), "lane": lane, "before": before,
            "after": first, "diag": diag, "again": again}


def smoke(tt, vector=(0, 0, 255, 2), lane=BROADCAST):
    """Slow manual clock, no external driver attached. Never a timing result."""
    def step(number):
        tt.clock_project_once(1)
        if number == 7:
            tt.clock_project_once(1)

    _check(tt)
    try:
        _prepare(tt, False)
        data = trial(tt, vector, lane, step)
        data["evidence"] = "smoke_only"
        print(json.dumps(data))
        return data
    finally:
        _release(tt)


def serve(tt, receive=input, send=print):
    """Run with the external driver disconnected or high-Z until armed.

    The host requests one transaction at a time. Every step is interlocked.
    Clock direction stays input even if a serial operation fails.
    """
    _check(tt)
    try:
        _prepare(tt, True)
        send("SV1 WAIT " + PROJECT)
        while True:
            fields = receive().strip().split()
            if len(fields) < 3 or fields[0] != "SV1":
                raise ValueError("protocol")
            tag = fields[1]
            prefix = "SV1 " + tag + " "
            if fields[2] == "hello":
                _check(tt)
                send(prefix + "ready " + PROJECT)
                continue
            if fields[2] == "stop":
                send(prefix + "stopped")
                return
            if fields[2] != "trial" or len(fields) != 8:
                raise ValueError("expected trial")
            _check(tt)

            def step(number):
                send(prefix + "edge " + str(number))
                if receive().strip() != prefix + "ack " + str(number):
                    raise ValueError("out of sequence")

            data = trial(tt, [int(x) for x in fields[3:7]], int(fields[7]), step)
            send(prefix + "raw " + json.dumps(data))
    finally:
        _release(tt)
