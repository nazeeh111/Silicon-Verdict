"""Independent byte-state emulator, stopped-clock validation and command trace."""

from firmware import mixed, stopped

from ..model import byte_array, require
from . import catalog


def packet(arm, enabled=15):
    return mixed.packet(0, 2, enabled, *arm["preload"])


def role(mode, lane):
    require(mode in catalog.LAYOUTS and 0 <= lane < 8, "lane")
    return 2 * (lane // 4) + (int(lane % 4 in (1, 2)) ^ int(mode == "swapped"))


def offsets(lane):
    return [lane * 2, lane * 2 + 1] if lane < 4 else [lane + 4]


def expected(mode, arm, enabled, n):
    require(
        type(n) is int and n in range(4) and type(enabled) is int and 0 <= enabled < 16,
        "control range",
    )
    value, mask, q, a = arm["preload"]
    product = value
    for _ in range(n):
        product = (product % 256) * (product // 256) ^ mask
    z = (q * 45**n + 37 * a * sum(45**k for k in range(n))) % 256
    values = []
    for i in range(8):
        active = enabled & (1 << role(mode, i))
        if i < 4:
            x = product if active else value
            values.extend(divmod(x, 256)[::-1])
        else:
            values.append(z if active else q)
    ref = 0 if n == 0 else (a & 15) | ((128 | (a & 112)) if n % 2 else 0)
    return values + [mask % 256, mask // 256, ref, 159 + 2**n]


def template():
    for n in (1, 2, 3):
        for tag, k in (("slow" + str(n) + "_start", 0), ("slow" + str(n), n)):
            yield tag, k
            yield tag + "_repeat", k
    yield from (
        ("start", 0),
        ("start_repeat", 0),
        ("trace", None),
        ("capture", 2),
        ("capture_repeat", 2),
    )


def compare(mode, arm, enabled, scans, strict=False):
    sequence = list(template())
    require(len(scans) == len(sequence), "scan count")
    for i, ((key, n), (tag, value)) in enumerate(zip(sequence, scans, strict=True)):
        require(tag == key, "unexpected command or read order")
        if key == "trace":
            require(value is None, "trace format")
        else:
            require(byte_array(value, 16), "state width")
            if i < 14:
                require(value == expected(mode, arm, enabled, n), "preflight " + key)
    want = expected(mode, arm, enabled, 2)
    observed = scans[-1][1]
    require(
        observed == scans[-2][1] and observed[12:] == want[12:],
        "scan stability, control, count or mask",
    )
    changed = [x ^ y for x, y in zip(observed, want, strict=True)]
    failed = [i for i, diff in enumerate(changed) if diff]
    relevant = set(arm["lanes"])
    misses = []
    collateral = []
    entire = []
    for lane in range(8):
        diff = sum(changed[t] << (8 * i) for i, t in enumerate(offsets(lane)))
        if diff:
            require(
                enabled & (1 << role(mode, lane)), "disabled implementation changed"
            )
            entire.append(lane)
            if lane in relevant and diff & (1 << arm["bit"]):
                misses.append(lane)
            if lane not in relevant or diff & ~(1 << arm["bit"]):
                collateral.append(lane)
    require(not failed or not strict, "bad control transaction")
    return {
        "mismatch": failed,
        "error_bytes": changed,
        "miss": misses,
        "other_bit_or_function": collateral,
        "word_failures": entire,
        "whole_state_correct": not failed,
    }


class Emulator:
    """Execute the bus operations themselves. Retain every read for the gate bench."""

    def __init__(self, mode):
        self.mode = mode
        self.actions = []
        self.ready = False
        self.buf = None
        self.armed = False

    def begin(self):
        require(not self.ready, "duplicate ownership")
        self.actions.append([0, 0, 0, 0, 0])
        self.ready = True
        return "ready_low"

    def step(self, enabled, a):
        require(self.ready and self.armed and self.buf[15] < 167, "inactive or overrun")
        buf = self.buf
        for i in range(8):
            if not (enabled & (1 << role(self.mode, i))):
                continue
            if i < 4:
                j = 2 * i
                y = buf[j] * buf[j + 1]
                buf[j] = (y % 256) ^ buf[12]
                buf[j + 1] = (y // 256) ^ buf[13]
            else:
                buf[4 + i] = (37 * a + 45 * buf[4 + i]) % 256
        buf[14] = ((buf[14] & 240) ^ (128 | (a & 112))) | (a & 15)
        buf[15] = 160 + ((2 * buf[15] + 1) & 7)

    def slow(self, release, cmd, value):
        self.actions.append([1, int(release), cmd, value, 0])
        if not release:
            require(cmd == value == 0 and self.ready, "reset")
            self.buf = [0] * 15 + [160]
            self.armed = False
        elif 32 <= cmd < 48:
            self.step(cmd - 32, value)
        elif cmd == 48:
            require(not self.armed, "double arm")
            self.armed = True
            self.buf[15] = 160
        else:
            require(self.ready and not self.armed, "late write")
            if cmd in (64, 65):
                self.buf[cmd - 64 : 8 : 2] = [value] * 4
            elif cmd == 80:
                self.buf[8:12] = [value] * 4
            else:
                require(16 <= cmd < 31, "unrecognized operation")
                self.buf[cmd - 16] = value

    def read(self, index):
        require(self.armed and self.ready and 0 <= index < 16, "read state")
        value = self.buf[index]
        self.actions.append([2, 0, index, 0, value])
        return value

    def pair(self, cmd, value, period):
        require(
            self.armed and self.buf[15] == 160 and period > 0 and 32 <= cmd < 48,
            "unprepared pulse",
        )
        self.actions.append([3, 0, cmd, value, 0])
        self.step(cmd - 32, value)
        self.step(cmd - 32, value)
        return b"compiled only"

    def isolate(self):
        self.actions.append([4, 0, 0, 0, 0])
        self.ready = False
        return "isolated"


def exercise(mode, arm, enabled, period=80000):
    model = Emulator(mode)
    scans = []

    def capture(tag, data):
        scans.append((tag, None if tag == "trace" else data))

    report = stopped.execute(model, mode, packet(arm, enabled), period, capture)
    verdict = compare(mode, arm, enabled, scans, True)
    require(
        report["expected"] == expected(mode, arm, enabled, 2)
        and not report["errors"]
        and verdict["whole_state_correct"]
        and not model.ready,
        "driver disagrees with independent oracle",
    )
    return model.actions
