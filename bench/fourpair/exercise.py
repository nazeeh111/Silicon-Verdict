"""Deliberately synthetic matched cases. No physical values or device I/O."""

from datetime import datetime, timedelta, timezone

from ..feedback.acquire import settings
from ..fourway import capture, catalog, fixture, plan
from ..model import require
from . import evidence, roster

PROCEDURE = (
    b"Artificial schedules, temperatures, readings and failures for code checks only.\n"
)
CONDITIONS = (("base", 25), ("hot", 60))


def tags():
    ref = min(
        k for k, v in catalog.read()["vectors"].items() if v["group"] == "reference"
    )
    return sorted(["w00717-3", "target", ref])


def prepare(root, ndevices=3, conditions=CONDITIONS, selected=None):
    root.mkdir(exist_ok=False, parents=True)
    for n in range(1, ndevices + 1):
        for env, temp in conditions:
            for mode in catalog.LAYOUTS:
                key = f"d{n}-{env}-{mode}"
                lock, procedure = roster.paths(root, key)
                lock.parent.mkdir(parents=True)
                procedure.write_bytes(PROCEDURE)
                config = settings(mode, energy=env == "base")
                config.update(
                    run_id=key,
                    device_id=f"d{n}",
                    condition_id=env,
                    temperature_c=temp,
                    selected=selected or tags(),
                    sweep_ps=list(range(1100, 3000, 200)),
                    repeats=2,
                    seed=8300 + n,
                )
                roster.write(lock, plan.build(config, PROCEDURE))


class Adapter(fixture.Adapter):
    def read(self, index):
        observed = super().read(index)
        if not self.fast or self.event[0] != "sample" or not 6 <= index < 14:
            return observed
        rig = self.rig
        _, tag, _, period = self.event
        case = rig.book["profile"]["arms"][tag]
        # Start from independent expected bytes so the single-layout fixture
        # does not contribute any of its own injected errors to this cohort.
        value = case["r"]
        mode = rig.book["layout"]
        odd = int(rig.book["device_id"][1:]) % 2 == 1
        hot = rig.book["condition_id"] == "hot"
        flip = (mode == "exchange4" and odd) ^ hot
        limits = {
            "direct": 2100,
            "skew": 2500,
            "signed": 1300 if flip else 1700,
            "binary": 1700 if flip else 1300,
        }
        method = rig.names[index - 6]
        # Retain one left-censored method and one pair of overlapping
        # methods to exercise the eligibility distinctions.
        if case["group"] == "directed" and rig.book["device_id"] == "d3":
            limits["direct"] = 1000
        if case["group"] == "reference" and odd:
            limits["signed"] = limits["binary"]
        if period < limits[method]:
            value ^= 1 << case["bit"]
        if method == "binary" and period < 2900:
            value ^= 1 << ((case["bit"] + 1) % 8)
        return value


class Rig(fixture.Fixture):
    def __init__(self, config, slot, fault):
        super().__init__(config, fault)
        self.when = (
            datetime(2026, 12, 16, tzinfo=timezone.utc) + timedelta(minutes=slot)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

    def environment(self):
        return self.book["voltage_mv"], self.book["temperature_c"], self.when

    def adapter(self, event):
        _, self.mask = plan.inputs(self.book, event)
        return Adapter(self, event)


def acquire(root, pin, *, exceptions=True, reversed_time=False):
    registration, plans = roster.reopen(root, pin)
    require(registration["source"] == plan.EXAMPLE, "software fixtures only")
    missing = {}
    raw = root / "raw"
    raw.mkdir(exist_ok=False)
    for slot, key in enumerate(
        run for block in registration["blocks"] for run in block["sequence"]
    ):
        if exceptions and key == "d2-base-four":
            missing[key] = {
                "kind": "absent",
                "reason": "Artificially missing device run",
            }
            continue
        fault = "control" if exceptions and key == "d1-hot-exchange4" else None
        unit = Rig(plans[key], 100 - slot if reversed_time else slot, fault)
        try:
            capture.collect(
                unit, *roster.paths(root, key), registration["plans"][key], raw / key
            )
        except ValueError as err:
            if not fault or str(err) != "reference or disabled-state fault":
                raise
            require(unit.isolated(), "failed test isolation")
            missing[key] = {
                "kind": "interrupted",
                "reason": "Injected guard control error",
            }
        else:
            require(not fault, "fault went undetected")
    if missing:
        roster.write(root / "exceptions.json", missing)


def exercise(root):
    prepare(root)
    pin = roster.freeze(root, 197)
    acquire(root, pin)
    end = evidence.close(root, pin)
    report = evidence.score(root, pin, end)
    require(
        report["source"] == "offline_fixture"
        and report["run_status"] == {"complete": 10, "absent": 1, "interrupted": 1}
        and len(report["rows"]) == 18
        and not report["physical_admission"],
        "fixture coverage",
    )
    answer = roster.write(root / "score.json", report)
    return {"source": report["source"], "roster": pin, "outcomes": end, "score": answer}
