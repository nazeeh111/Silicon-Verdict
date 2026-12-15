"""Artificial measurements to rehearse the complete experiment. No equipment."""

from ..feedback.acquire import settings as artificial
from ..feedback.acquire import waveform
from ..model import require, sha
from ..recording import line
from . import catalog, model, plan, reader


def settings(layout, family, energy=True, all_cases=False):
    cfg = artificial(layout, energy)
    candidates = sorted(
        tag
        for tag, row in catalog.read(layout)["vectors"].items()
        if row["family"] == family
    )
    require(candidates, "unknown test family")
    targets = [family + "-target", family + "-draw0", family + "-draw1"]
    return dict(
        cfg,
        selected=candidates if all_cases else sorted(targets),
        run_id=f"offline-{layout}-{family}",
    )


class Fixture:
    source = plan.EXAMPLE

    def __init__(self, f):
        require(
            f["source"] == self.source and f["exposure"] is None, "synthetic plans only"
        )
        self.f = f
        self.idle = True

    def environment(self):
        return 1000, 25, "2026-12-15T00:00:00Z"

    def isolated(self):
        return self.idle

    def calibrate(self, period):
        return waveform(period, False)

    def trace(self, event):
        active = self.f["calibration"]["energy"] is not None
        data = waveform(event[-1], active)
        microamps = {"idle": 120, "first": 200, "second": 240}.get(event[0], 300)
        return data.replace(b",1000,200\n", f",1000,{microamps}\n".encode())

    def errors(self, event):
        kind, tag, rep, period = event
        if kind != "sample":
            return {}
        spec = self.f["profile"]["arms"][tag]
        bit = spec["bit"]
        n = self.f["selected"].index(tag) % 3
        values = (
            (1400, 1400, 2200, 2200),
            (2200, 2200, 1400, 1400),
            (1400, 2200, 2200, 1400),
        )[n]
        faults = {
            model.offsets(i)[bit // 8]: 1 << (bit % 8)
            for i, t in zip(spec["lanes"], values, strict=True)
            if period < t
        }
        if rep == 0 and period == min(self.f["sweep_ps"]):
            faults[8 if spec["family"] == "product" else 0] = 1
        return faults

    def adapter(self, event):
        fixture = self

        class Device(model.Emulator):
            faults = None

            def begin(self):
                fixture.idle = False
                return super().begin()

            def pair(self, cmd, value, period):
                super().pair(cmd, value, period)
                self.faults = fixture.errors(event)
                return fixture.trace(event)

            def read(self, index):
                x = super().read(index)
                return x if self.faults is None else x ^ self.faults.get(index, 0)

            def isolate(self):
                fixture.idle = True
                return super().isolate()

        return Device(self.f["layout"])


def write_plan(dest, cfg):
    dest.mkdir(exist_ok=False, parents=True)
    (dest / "settings.json").write_bytes(line(cfg))
    procedure = dest / "procedure.txt"
    procedure.write_bytes(b"Injected clocks, replies and rail values. Software only.\n")
    lock = dest / "plan.json"
    f = plan.build(cfg, procedure.read_bytes())
    lock.write_bytes(line(f))
    pin = sha(lock)
    (dest / "pin.txt").write_text(pin + "\n")
    return f, lock, procedure, pin


def exercise(dest, layout, family, energy=True, all_cases=False):
    f, lock, procedure, pin = write_plan(
        dest, settings(layout, family, energy, all_cases)
    )
    with (dest / "commands.jsonl").open("xb") as s:
        for cmd in reader.commands(f, pin):
            s.write(line(cmd))
    data = reader.collect(Fixture(f), lock, procedure, pin, dest / "raw")
    (dest / "digest.txt").write_text(data["final_digest"] + "\n")
    (dest / "analysis.json").write_bytes(line(data))
    return data
