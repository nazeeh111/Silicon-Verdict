"""Whole-program rehearsal. Artificial clocks, synthetic answers, no device I/O."""

from datetime import datetime, timedelta, timezone

from ..feedback.acquire import waveform
from ..mixed import fixture, model, plan, reader
from ..model import require, sha
from ..recording import line
from . import report, roster

PROCEDURE = b"Artificial traces and replies only. No lab access or authorization.\n"


class Example(fixture.Fixture):
    def __init__(self, f, slot):
        super().__init__(f)
        self.stamp = (
            datetime(2026, 12, 15, tzinfo=timezone.utc) + timedelta(minutes=slot)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

    def environment(self):
        return self.f["voltage_mv"], self.f["temperature_c"], self.stamp

    def errors(self, event):
        kind, tag, _, period = event
        if kind != "sample":
            return {}
        arm = self.f["profile"]["arms"][tag]
        bit = arm["bit"]
        # Inject a sign change in the second condition and a different
        # within-die switch on even devices after the assignment permutation.
        swapped = self.f["layout"] == "swapped"
        even = int(self.f["device_id"][-1]) % 2 == 0
        hot = self.f["condition_id"] == "hot"
        steps = [1400, 1400, 2200, 2200]
        if (swapped and even) ^ hot:
            steps.reverse()
        return {
            model.offsets(lane)[bit // 8]: 1 << (bit % 8)
            for lane, limit in zip(arm["lanes"], steps, strict=True)
            if period < limit
        }


def prepare(root, devices=6, energy=True, conditions=(("base", 25), ("hot", 60))):
    root.mkdir(parents=True, exist_ok=False)
    for i in range(devices):
        for env, temperature in conditions:
            for layout in roster.ORDER:
                key = f"{env}-{i}-{layout}"
                cfg = dict(
                    fixture.settings(layout, "filter", energy),
                    run_id=key,
                    device_id=f"virtual{i}",
                    repeats=2,
                    selected=["filter-target"],
                    sweep_ps=[1200, 1500, 1800, 2400],
                    temperature_c=temperature,
                    condition_id=env,
                )
                lock, doc = roster.paths(root, key)
                lock.parent.mkdir(parents=True)
                doc.write_bytes(PROCEDURE)
                lock.write_bytes(line(plan.build(cfg, PROCEDURE)))
    return roster.freeze(root, 108721)


def record(root, pin, absent="hot-5-mixed", stop="base-4-swapped"):
    data, plans = roster.reopen(root, pin)
    require(data["source"] == plan.EXAMPLE, "offline rehearsal only")
    outcomes = {}
    for i, block in enumerate(data["blocks"]):
        for j, key in enumerate(block["sequence"]):
            if key == absent:
                outcomes[key] = {"kind": "absent", "reason": "injected missing device"}
                continue
            f = plans[key]
            instance = Example(f, 2 * i + j)
            folder = root / "raw" / key
            args = (*roster.paths(root, key), data["plans"][key], folder)
            if key == stop:
                instance.calibrate = lambda p: waveform(p, False, third=True)
                try:
                    reader.collect(instance, *args)
                except ValueError as err:
                    require(
                        "exactly two clock pulses" in str(err), "unexpected failure"
                    )
                    reason = str(err)
                else:
                    raise ValueError("third edge was accepted")
                end, _ = report.partial(folder, f, data["plans"][key])
                outcomes[key] = {
                    "kind": "interrupted",
                    "end": end,
                    "reason": "injected third edge, " + reason,
                }
                continue
            final = reader.collect(instance, *args)
            outcomes[key] = {"kind": "complete", "end": final["final_digest"]}
    path = root / "outcomes.json"
    with path.open("xb") as stream:
        stream.write(
            line({"schema": report.SCHEMA, "roster": pin, "results": outcomes})
        )
    return sha(path)


def exercise(root):
    pin = prepare(root)
    end = record(root, pin)
    score = report.score(root, pin, end)
    (root / "replayed.json").write_bytes(line(score))
    return score
