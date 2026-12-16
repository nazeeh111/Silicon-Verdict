"""Offline instrument rehearsal. All injected mismatches are synthetic."""

from ..feedback.acquire import settings, waveform
from ..model import require, sha
from ..recording import line
from . import capture, catalog, plan


class Adapter:
    def __init__(self, rig, event):
        self.rig = rig
        self.event = event
        self.fast = False
        self.counter = 0
        self.reads = 0

    def begin(self):
        self.rig.idle = False
        return "ready_low"

    def slow(self, enabled, op, value):
        if not enabled:
            self.preload = None
            self.counter = 0
        elif op == 31:
            self.preload = value
        elif op == 48:
            self.a = value
            self.counter = 0
        else:
            require(op == 32 + self.rig.mask and value == self.a, "capture payload")
            self.counter += 1

    def pair(self, cmd, value, period):
        require(
            cmd == 32 + self.rig.mask
            and value == self.a
            and self.counter == 0
            and period == self.event[-1],
            "pair protocol",
        )
        self.fast = True
        self.counter = 2
        data = waveform(period, self.rig.energy, self.rig.error == "extra_edge")
        current = 120 + 15 * self.rig.mask
        return data.replace(b",1000,200\n", f",1000,{current}\n".encode())

    def read(self, i):
        f = self.rig
        field = {"a": self.a, "b": self.preload}
        v = capture.expected(f.layout, field, f.mask, self.counter)[i]
        if not self.fast:
            return v ^ int(f.error == "preload" and i == 4)
        self.reads += 1
        if f.error == "repeat" and self.reads == 31:
            v ^= 1
        if f.error == "control" and i == 3:
            v ^= 1
        if self.event[0] == "sample" and 6 <= i < 14:
            _, tag, _, period = self.event
            target = f.book["profile"]["arms"][tag]
            name = self.rig.names[i - 6]
            if (
                period
                < {"direct": 2200, "binary": 1300, "skew": 2000, "signed": 1700}[name]
            ):
                v ^= 1 << target["bit"]
            if period < 2000 and name == "binary":
                v ^= 1 << ((target["bit"] + 1) % 8)
        return v

    def isolate(self):
        self.rig.idle = True
        return "isolated"


class Fixture:
    source = plan.EXAMPLE

    def __init__(self, book, error=None):
        require(
            book["source"] == self.source and book["exposure"] is None, "fixture only"
        )
        self.book = book
        self.layout = book["layout"]
        self.energy = book["calibration"]["energy"] is not None
        self.names = [catalog.NAMES[i] for i in capture.fw.POSITIONS[self.layout]]
        self.error = error
        self.idle = True

    def environment(self):
        return 1000, 25, "2026-12-16T00:00:00Z"

    def isolated(self):
        return self.idle

    def calibrate(self, period):
        return waveform(period, False)

    def adapter(self, event):
        _, self.mask = plan.inputs(self.book, event)
        return Adapter(self, event)


def prepare(root, mode, energy):
    root.mkdir(parents=True, exist_ok=False)
    cfg = {
        **settings(mode, energy),
        "selected": list(catalog.ALIASES),
        "sweep_ps": [1100, 1300, 1500, 1700, 1900, 2100, 2300],
    }
    (root / "settings.json").write_bytes(line(cfg))
    procedure = root / "procedure.txt"
    procedure.write_bytes(
        b"No device. Injected arithmetic, timestamps, thresholds and waveforms.\n"
    )
    f = plan.build(cfg, procedure.read_bytes())
    lock = root / "plan.json"
    lock.write_bytes(line(f))
    pin = sha(lock)
    (root / "pin.txt").write_text(pin + "\n")
    return f, lock, procedure, pin


def exercise(root, mode, energy=True, error=None):
    f, lock, procedure, pin = prepare(root, mode, energy)
    with (root / "commands.jsonl").open("xb") as stream:
        for row in capture.commands(f, pin):
            stream.write(line(row))
    raw = root / "raw"
    report = capture.collect(Fixture(f, error), lock, procedure, pin, raw)
    tail = report["final_digest"]
    (root / "digest.txt").write_text(tail + "\n")
    (root / "analysis.json").write_bytes(line(report))
    require(
        line(capture.replay(lock, procedure, pin, raw, tail)) == line(report),
        "replay drift",
    )
    return report
