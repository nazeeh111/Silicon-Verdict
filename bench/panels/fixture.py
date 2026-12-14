"""Deterministic software rig. All numbers and failures are artificial."""

from ..feedback.acquire import settings as artificial
from ..feedback.acquire import waveform
from ..model import dumps, require, sha
from . import archive, compressed, model, plan


def settings(layout, energy=True, selected=None, suite=None):
    params = artificial(layout, energy)
    if suite is not None:
        params["suite"] = suite
        if selected is None:
            selected = sorted(plan.menu_for(layout, suite)["vectors"])
    params["selected"] = (
        sorted(plan.catalog.read(layout)["vectors"])[:3]
        if selected is None
        else selected
    )
    params["run_id"] = "offline-" + layout
    return params


class Fixture:
    source = plan.EXAMPLE

    def __init__(self, f):
        require(f["source"] == plan.EXAMPLE, "refusing non-fixture experiment")
        self.f = f
        self.idle = True

    def environment(self):
        return 1000, 25, "2026-12-14T06:00:00Z"

    def isolated(self):
        return self.idle

    def calibrate(self, p):
        return waveform(p, False)

    def trace(self, event):
        power = self.f["calibration"]["energy"] is not None
        trace = waveform(event[-1], power)
        if event[0] == "null":
            trace = trace.replace(b",1000,200\n", b",1000,120\n")
        return trace

    def errors(self, event):
        kind, tag, _, period = event
        if kind != "sample":
            return {}
        if "suite" in self.f:
            return compressed.faults(self.f, event)
        spec = self.f["profile"]["arms"][tag]
        cfg = self.f["selected"].index(tag) % 3
        limits = [
            (1400, 1400, 2200, 2200),
            (2050, 2050, 1300, 1300),
            (1300, 2200, 2200, 1300),
        ][cfg]
        bit = spec["bit"]
        mask = self.f["layout"] == "mask"
        return {
            2 * i + bit // 8 if mask else i: 1 << (bit % 8)
            for i, t in zip(spec["lanes"], limits, strict=True)
            if period < t
        }

    def adapter(self, event):
        fixture = self

        class Mimic(model.Recorder):
            faults = None

            def begin(self):
                fixture.idle = False
                return super().begin()

            def pair(self, cmd, value, period):
                super().pair(cmd, value, period)
                self.faults = fixture.errors(event)
                return fixture.trace(event)

            def read(self, index):
                return super().read(index) ^ (
                    0 if self.faults is None else self.faults.get(index, 0)
                )

            def isolate(self):
                fixture.idle = True
                return super().isolate()

        return Mimic(self.f["layout"])


def exercise(dest, layout, energy=True, selected=None, suite=None):
    cfg = settings(layout, energy, selected, suite)
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "settings.json").write_bytes(archive.line(cfg))
    doc = dest / "procedure.txt"
    doc.write_bytes(b"Artificial pulse and readback exercise. No hardware.\n")
    f = plan.build(cfg, doc.read_bytes())
    path = dest / "plan.json"
    path.write_bytes(archive.line(f))
    pin = sha(path)
    (dest / "pin.txt").write_text(pin + "\n")
    with (dest / "commands.jsonl").open("xb") as out:
        for entry in model.commands(f, pin):
            out.write(archive.line(entry))
    out = archive.collect(Fixture(f), path, doc, pin, dest / "raw")
    (dest / "digest.txt").write_text(out["final_digest"] + "\n")
    (dest / "analysis.json").write_text(dumps(out) + "\n")
    return out
