"""Create reproducible software fixtures for a two-vehicle study. No equipment."""

import shutil

from scripts.designs import TASKS

from .. import archive, fixture, model, study
from ..model import digest, require, sha
from . import campaign, reader
from .reader import FOLDER, read

CONTROL = (
    FOLDER / "calibration-vehicle.json",
    FOLDER.parents[1] / "benchmark/rehearsal/vehicle.json",
)


def profile(root, which):
    root.mkdir()
    source = CONTROL[which]
    seed = root / "vehicle.json"
    shutil.copyfile(source, seed)
    vehicle = read(seed)
    unique = "future" if which else "earlier"
    stage = "prospective" if which else "calibration"
    devices = [unique + "-" + str(n) for n in range(1, 5)]
    task_layout = reader.identity(vehicle, sha(seed))
    design = {
        "role": stage,
        "schema": "sv-fixture-v1",
        "evidence": "fixture",
        "enrolled": devices,
        "process": "fixture_process",
        "endpoint": "two_edge_period",
        "clock_threshold_mv": 500,
        "gds_sha256": digest(("fixture-" + unique).encode()),
        "run_id": unique,
        "periods_ps": {},
        "features": {},
        "controls": {},
        **task_layout,
    }
    for bank in study.BANKS:
        for j, copies in enumerate(bank):
            for i, lane in enumerate(copies):
                key = str(lane)
                design["periods_ps"][key] = [1730, 1840, 1910][j] + i * 8
                design["features"][key] = {
                    "logic_stages": 6 - j,
                    "wire_fraction": [0.85, 0.12, 0.40][j],
                    "fanout": 9 - j,
                    "clock_skew_ps": 1.5 * i,
                }
    (root.parent / ("template-" + unique)).mkdir()
    template, setup, _ = fixture.example(root.parent / ("template-" + unique))
    plan = read(template)
    out = read(setup)
    p = root / "plan.json"
    plan["vectors"] = [[0, 0, 1, 0], [7, 1, 4, 2], [6, 7, 5, 13]]
    plan["energy_lanes"] = []
    plan["sweep_ps"] = [1000, 1250, 1500, 1750, 2000, 2250, 2500]
    p.write_bytes(campaign.encode(plan))
    design["plans"] = [sha(p)]
    (root / "layout.json").write_bytes(campaign.encode(design))
    out["calibration"]["energy"] = None
    return out


def response(tasks, a, b, lane, edges):
    out = (
        [a, a ^ b]
        + [(TASKS[t][0] * a + TASKS[t][1] * b) % 256 for t in tasks for _ in range(6)]
        + [a ^ b]
    )
    return [v if lane == -1 or i == lane else 0 for i, v in enumerate(out)] + [edges]


def write_fixture(root, forecast, base, die_index):
    """The numbers, recordings and dates generated here are all artificial."""
    doc = read(forecast)
    require(
        doc["evidence"] == "fixture" and base["evidence"] == "fixture",
        "software example only",
    )
    die = doc["enrolled"][die_index]
    dest = root / "runs" / die
    (dest / "traces").mkdir(parents=True)
    p = dest / "plan.json"
    s = dest / "setup.json"
    shutil.copyfile(root / "plan.json", p)
    plan = read(p)
    setup = {
        **base,
        "run_id": doc["run_id"],
        "prediction_sha256": sha(forecast),
        "plan_sha256": sha(p),
        "device_id": die,
        "gds_sha256": doc["gds_sha256"],
    }
    s.write_bytes(campaign.encode(setup))
    tasks = [doc["task"][k] for k in ("2", "8")]
    with (dest / "raw.jsonl").open("xb") as stream:
        chain = "0" * 64

        def store(value):
            nonlocal chain
            raw = campaign.encode({"previous": chain, "data": value})
            stream.write(raw)
            chain = digest(raw)

        store(archive.header(p, s, forecast))
        for index, event in enumerate(archive.events(plan)):
            f = archive.trace_path(dest, index)
            kind = event[0]
            period = (
                setup["calibration"]["reference_ps"]
                if kind == "reference"
                else event[3]
            )
            fixture.waveform(f, period, kind)
            row = {
                "index": index,
                "event": event,
                "trace_sha256": sha(f),
                "utc": "2001-01-01T00:00:00Z",
            }
            if kind != "reference":
                v = model.stimulus(plan, event)
                lane = event[4]
                first = response(tasks, *v[:2], lane, 6)
                last = response(tasks, *v[2:], lane, 8)
                if kind == "timing":
                    for bank_id, bank in enumerate(study.BANKS):
                        for arm, replicas in enumerate(bank):
                            boundary = (2250, 1500, 2000)[arm]
                            if doc["role"] == "prospective" and bank_id == 1:
                                boundary = (1500, 2000, 1750)[arm]
                            for n in replicas:
                                if (
                                    die_index == 2
                                    and bank_id == 0
                                    and n == replicas[1]
                                    and arm == 2
                                ):
                                    miss = True
                                else:
                                    miss = period < boundary
                                if miss:
                                    last[n] ^= 1
                row.update(
                    dut={
                        "vector": v,
                        "lane": lane,
                        "before": first,
                        "after": last,
                        "again": last,
                        "diag": v + [83, 86],
                    },
                    voltage_mv=1001,
                    temperature_c=25.1,
                )
            store(row)
        store({"sealed": index + 1})


def demo(base):
    base.mkdir(parents=True, exist_ok=False)
    training, target, seal = [
        base / k for k in ("calibration", "prospective", "sealed")
    ]
    cal = profile(training, 0)
    later = profile(target, 1)
    for i in range(3):
        write_fixture(training, training / "layout.json", cal, i)
    keys = (
        training,
        target,
        sha(training / "layout.json"),
        sha(target / "layout.json"),
    )
    require(not (target / "runs").exists(), "unblinded example")
    published = campaign.freeze(*keys, seal)
    (base / "example-hashes.json").write_bytes(
        campaign.encode(
            {
                "kind": "fixture",
                "calibration": keys[2],
                "target": keys[3],
                "frozen": published,
            }
        )
    )
    for i in range(3):
        write_fixture(target, seal / "prediction.json", later, i)
    result = campaign.replay(*keys, seal, published)
    (base / "result.json").write_bytes(campaign.encode(result))
    require(
        result["evidence"] == "fixture"
        and result["absent"] == ["future-4"]
        and [t["complete_cases"] for t in result["tasks"]] == [2, 3],
        "fixture accounting",
    )
    return result
