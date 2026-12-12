"""Synthetic protocol fixture. No instrument access, silicon records or hardware claims."""

import csv
from pathlib import Path

from .archive import collect
from .model import LANES, POWER, digest, dumps, expected, sha, stimulus
from .reduce import summarize, write_csv


def example(root):
    frozen, plan, setup = root / "prediction.json", root / "plan.json", root / "setup.json"
    fake = digest(b"fixture-only")
    f = dict(schema="sv-fixture-v1", evidence="fixture", gds_sha256=fake,
             run_id="fixture", lanes={str(n): f"fixture_{n}" for n in LANES},
             periods_ps={str(n): 1000 + 50 * n for n in LANES})
    frozen.write_text(dumps(f) + "\n")
    p = dict(schema="sv-plan-v1", condition_id="fixture", voltage_mv=1000, temperature_c=25,
             tolerance_mv=10, tolerance_c=2, vectors=[[0, 0, 255, 2], [127, 5, 128, 2]],
             sweep_ps=[1000, 1500, 2000, 2500], guard_ps=4000, repeats=2, seed=140,
             energy_lanes=[2, 8])
    plan.write_text(dumps(p) + "\n")
    c = dict(id="fixture", valid_from="2000-01-01T00:00:00Z", valid_until="2100-01-01T00:00:00Z",
             min_period_ps=800, min_high_ps=250, min_low_ps=250, low_max_mv=100,
             high_min_mv=800, threshold_mv=500, u_clock_mv=5, min_clock_mv=-50,
             max_clock_mv=1000, max_sample_ps=25, u_ps=10, u_mv=1,
             u_c=0.5, tolerance_ps=50, reference_ps=2000, reference_u_ps=5,
             energy=dict(rail="fixture", start_ps=-200, stop_ps=5000, u_pj=3))
    s = dict(schema="sv-setup-v1", evidence="fixture", lab_id="fixture", device_id="fixture",
             lot_id="fixture", carrier_id="fixture", sdk_id="fixture", run_id="fixture",
             prediction_sha256=sha(frozen), plan_sha256=sha(plan), gds_sha256=fake,
             firmware_sha256=fake, bridge_sha256=fake, procedure_sha256=fake, calibration=c)
    setup.write_text(dumps(s) + "\n")
    return plan, setup, frozen


def waveform(path, period, kind):
    power = kind in POWER
    with path.open("x", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["time_ps", "clk_mv"] + (["vdd_mv", "current_ua"] if power else []))
        for t in range(-500, period + 1550, 25):
            high = 0 <= t < 400 or period <= t < period + 400
            current = 300000 if kind == "active" else 100000
            writer.writerow([t, 900 if high else 0] + ([1000, current] if power else []))


class Fixture:
    evidence = "fixture"

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def observe(self, event, path, plan, setup):
        if event[0] == "reference":
            waveform(path, setup["calibration"]["reference_ps"], "reference")
            return {}
        kind, _, _, requested, lane = event
        waveform(path, requested, kind)
        vector = stimulus(plan, event)
        a, b, c, d = vector
        before = expected(a, b, 6, lane)
        after = expected(c, d, 8, lane)
        if kind == "timing":
            for n, limit in ((2, 1500), (3, 2000), (5, 4000), (7, 2500), (8, 1500), (11, 2000)):
                if requested < limit:
                    after[n] ^= 1
            if requested == 2000:
                after[6] ^= 1  # deliberate nonmonotonic reversal
        data = dict(vector=vector, lane=lane, before=before, after=after, again=after.copy(),
                    diag=vector + [0x53, 0x56])
        return dict(dut=data, voltage_mv=1001, temperature_c=25.1)


def rehearse(root: Path):
    root.mkdir(parents=True, exist_ok=False)
    plan, setup, frozen = example(root)
    collect(root / "run", plan, setup, frozen, Fixture())
    for energy, name in ((False, "boundaries.csv"), (True, "energy.csv")):
        rows = summarize(root / "run", frozen, energy)
        with (root / name).open("x", newline="") as stream:
            write_csv(rows, stream)
