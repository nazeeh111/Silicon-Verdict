"""Bind pulse inspector views to offline-checkable voltage samples and decisions."""

import argparse
import csv
import io
import json
from pathlib import Path

from asic.recurrence import archives
from asic.recurrence import audit as timing
from bench.feedback import windows
from characterization.carrier import audit as paths
from characterization.carrier import drive
from manufacturing.records import digest, formatted, require

from . import comparison, cone, integrity, signals, simulator, wide

DEST = Path(__file__).resolve().parents[2] / "docs/feedback/data.js"


def load(path):
    return json.loads(path.read_bytes())


def static():
    table, sheet = timing.derive()
    require(
        (archives.RECORDS / "contrasts.csv").read_bytes() == sheet, "period contrasts"
    )
    (arm,) = [
        a
        for a in table["comparisons"]
        if a["layout"] == "two" and a["comparison"] == "model"
    ]
    require(
        arm["methods"] == ["binary", "skew"]
        and arm["selected"]["ab"] == [205, 2]
        and arm["selected"]["target"] == 1
        and arm["selected"]["states"] == [2, 3, 28]
        and not arm["cleared"],
        "different decision",
    )
    rows = {}
    for r in csv.DictReader(io.StringIO(sheet.decode())):
        if r["layout"] == "two" and r["comparison"] == "model":
            key = r["corner"] + "-" + r["copy"]
            rows[key] = {k: int(v) if k.endswith("_fs") else v for k, v in r.items()}
    require(len(rows) == 6, "corner or copy missing")
    grid = windows.panel()
    require(
        formatted(grid) == (windows.BASE / "windows.json").read_bytes(), "pulse grid"
    )
    return rows, grid["layouts"]["two"]


def capture():
    data = {}
    for folder, section in comparison.audit().items():
        corner = section["view"]
        r = load(integrity.HOME / folder / (corner + "-boundaries.json"))
        trials = {}
        for tag, v in section["readings"].items():
            state = r["observations"][tag]
            graphs = section["displayed"][tag]
            pos = cone.PATIENT if section["patient"] else cone.FIRST
            trials[tag] = {
                **v,
                **graphs,
                "states": {
                    str(k): state["states"][str(k)]
                    for k in [*cone.TARGET, *(i - 1 for i in cone.TARGET)]
                },
                "clock": {
                    str(k): [
                        t - pos * 1000
                        for t in state["clock"][str(k) + "_CLK"]["rises_fs"][3:]
                    ]
                    for k in cone.TARGET
                },
                "top_ok": state["top_ok"],
                "name": corner + "-" + tag + ".json",
            }
        data[folder] = {
            "verdict": section["verdict"],
            "run": section["run"],
            "trials": trials,
        }
    return data


def preload():
    out = {}
    w = wide.audit(integrity.Replay())
    require(formatted(w) == wide.TARGET.read_bytes(), "preparation report")
    for k, v in load(signals.OUT)["rows"].items():
        name, corner, _ = k.split("-")
        expected = corner + "-load" if name == "patient" else corner
        stage = "transient-load" if name == "patient" else "transient-settle"
        receipt = load(integrity.HOME / expected / (stage + ".json"))
        require(
            receipt["manifest"]["files"][integrity.PREFIX + k + ".json"]
            == v["source_sha256"],
            "misassigned voltage file",
        )
        out[k] = {**v, "run": receipt["pin"], "name": k + ".json"}
    return out, w["matched_ramp"]


def delivery():
    s = paths.load()
    sites = drive.locations()
    cases = {}
    for key, score in s["cases"].items():
        cases[key] = {
            **s["plots"][key],
            "run": s["pins"][key],
            "name": key + ".json",
            "status": score["status"],
            "guard": score["qualified"],
            "idle": score["peak_idle_per_mille"],
            "probe": {k: v["probe"] for k, v in score["stages"].items()},
        }
    return {
        "sites": sites,
        "cases": cases,
        "comparisons": s["contrasts"],
        "summary": paths.summary(s),
    }


def export():
    models, g = static()
    prep, delays = preload()
    for k, r in models.items():
        signals = delays[r["corner"]]
        j = int(r["copy"]) - 1
        for n, word in [(j, "first"), (j + 2, "second")]:
            require(
                r["directed_" + word + "_fs"]
                == signals[str(cone.LANES[n])]["directed_period_fs"],
                "different directed endpoints in " + k,
            )
    return {
        "schema": "sv5-pulse-inspector-1",
        "physical": False,
        "approved": False,
        "corners": simulator.VIEWS,
        "capture": capture(),
        "preload": prep,
        "timing": models,
        "grid": g,
        "paths": delivery(),
        "delays": delays,
    }


def encode(obj):
    body = json.dumps(
        obj, ensure_ascii=True, allow_nan=False, separators=(",", ":"), sort_keys=True
    )
    return (
        "// Generated by python3 -m characterization.transient.export\n"
        "globalThis.SV_PULSES=" + body.replace("<", "\\u003c") + ";\n"
    ).encode()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    require(not (args.write and args.check), "conflicting requests")
    obj = export()
    b = encode(obj)
    if args.write:
        DEST.write_bytes(b)
    require(DEST.read_bytes() == b, "pulse inspector differs")
    print(
        digest(b),
        len(b),
        "bytes",
        sum(len(d["trials"]) for d in obj["capture"].values()),
        "capture trials,",
        len(obj["preload"]),
        "preloads,",
        len(obj["paths"]["cases"]),
        "delivery trials.",
    )
