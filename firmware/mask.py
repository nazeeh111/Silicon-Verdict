"""Driver for two-edge byte products. No I/O occurs without a supplied adapter."""


def byte(x):
    return type(x) is int and 0 <= x < 256


def word(x):
    if type(x) is not int or not 0 <= x < 65536:
        raise ValueError("16-bit unsigned word required")
    return [x & 255, x >> 8]


def prepare(u, v):
    lo, hi = word(u)
    word(v)
    return [lo, hi, *word((lo * hi) ^ v)]


def predict(payload, count, override=None):
    """Compute a snapshot using arithmetic only, independent of implementation."""
    if (
        len(payload) != 4
        or not all(byte(n) for n in payload)
        or type(count) is not int
        or not 0 <= count <= 3
    ):
        raise ValueError("bad frame")
    a, b, lo, hi = payload
    regs = [a, b] * 6 + [lo, hi, 0]
    if override is not None:
        if type(override) is not int or not 0 <= override < 15:
            raise ValueError("invalid independent address")
        regs[override] = 0x5A
    m = regs[12] + 256 * regs[13]
    for _ in range(count):
        for i in range(0, 12, 2):
            regs[i : i + 2] = word((regs[i] * regs[i + 1]) ^ m)
        regs[14] = ((regs[14] ^ 0xF0) & 0xF0) | 15
    return regs + [159 + 2**count]


def expected(mode, payload):
    if not byte(mode):
        raise ValueError("mode byte")
    if 96 <= mode <= 99:
        return predict(payload, mode - 96)
    if 112 <= mode <= 126:
        return predict(payload, 2, mode - 112)
    raise ValueError("reserved mode")


def run(adapter, u, v, period_ps, append):
    """Read two scans after each preload and burst. Never judge the waveform."""
    data = prepare(u, v)
    if type(period_ps) is not int or period_ps <= 0 or not callable(append):
        raise ValueError("period and log sink required")
    wants = [predict(data, i) for i in range(4)]
    if wants[1][:12] != word(v) * 6:
        raise RuntimeError("bad launch")

    def observe(key):
        values = [adapter.read(k) for k in range(16)]
        append(key, list(values))
        if not all(byte(n) for n in values):
            raise ValueError("read is not a byte")
        return values

    def scans(key, wanted):
        a = observe(key)
        b = observe(key + "_again")
        if a != b or a != wanted:
            raise RuntimeError("bad stopped read " + key)

    def reset(key):
        adapter.slow(False, 0, 0)
        for command, value in zip((64, 65, 28, 29), data):
            adapter.slow(True, command, value)
        adapter.slow(True, 30, 0)
        adapter.slow(True, 48, 255)
        scans(key, wants[0])

    try:
        if adapter.begin() != "ready_low":
            raise RuntimeError("clock is not ready")
        for n in (1, 2, 3):
            label = "slow" + str(n)
            reset(label + "_before")
            for _ in range(n):
                adapter.slow(True, 47, 255)
            scans(label, wants[n])
        reset("before")
        trace = adapter.pair(47, 255, period_ps)
        append("trace", trace)
        left = observe("after")
        right = observe("after_again")
        want = wants[2]
        return {
            "u": u,
            "v": v,
            "expected": want,
            "same": left == right,
            "controls": left == right and left[12:] == want[12:],
            "mismatch": [
                k for k in range(16) if left[k] != want[k] or right[k] != want[k]
            ],
            "changed_bits": v ^ (want[0] + 256 * want[1]),
            "trace_checked": False,
            "authorized": False,
        }
    finally:
        if adapter.isolate() != "isolated":
            raise RuntimeError("isolation unconfirmed")
