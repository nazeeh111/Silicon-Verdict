"""Independently replay the electrical traces against the frozen model inputs."""

import argparse
import json
from math import isfinite

from asic.accumulator.study import unpack
from asic.recurrence import archives
from characterization.transient import integrity
from manufacturing.records import digest, formatted, require

from . import decks, independent, predict
from . import simulate as run

STAGE = "transient-aperture"
ROOT = predict.HERE / "records"
BASE = integrity.PREFIX + "aperture/"
SAMPLES = tuple(
    (corner, condition) for corner in predict.VIEWS for condition in run.CONDITIONS
)
PROTOCOL = "reduced_circuit_simulation"


def accepted_fields(row, case, arm, corner, condition):
    meta = row["model"]
    info = row["record"]
    stat = row["observations"]
    reference = decks.inputs()[f"{arm}/{corner}/{condition}"]
    require(
        [meta["arm"], meta["corner"], meta["which"]] == [arm, corner, condition]
        and info["input_sha256"] == reference["deck"]
        and digest(formatted(meta)) == reference["model"]
        and meta["columns"] == info["columns"]
        and digest(formatted(info["columns"])) == reference["columns"]
        and row["status"] == "HOLD"
        and row["approval"] is row["physical"] is False,
        "wrong circuit, conditions or claim",
    )
    integrity.versions(row["tool"])
    require(
        info.get("solver_messages", []) in ([], integrity.STEPS)
        and 20 <= info["rows"] <= 200000
        and (info["rows"] + 1999) // 2000 == row["chunks"]
        and len(row["uncompressed_sha256"]) == 64,
        "missing data or startup problem",
    )
    require(
        stat["state"] == ("unqualified" if stat["wrong"] else "qualified")
        and stat["clocks"] == 122
        and min(stat["sample_ps"]) < 73000 < max(stat["sample_ps"])
        and abs(stat["sample_ps"][-1] - meta["stop_ps"]) < 0.001
        and len(stat["clock_sha256"]) == 64
        and [r["wire"] for r in stat["signals"]] == meta["targets"]
        and [r["Q"] for r in stat["signals"]] == stat["bits"]
        and len(stat["bits"]) == len(case["lanes"]) == 4
        and all(x in (0, 1, None) for x in stat["bits"]),
        "inconsistent observation",
    )
    if not stat["wrong"]:
        for s in stat["signals"]:
            clocks = s["clock_ps"]
            require(
                s["Q"] is not None
                and len(clocks) == 2
                and all(isfinite(t) for t in clocks)
                and clocks[0] < clocks[1]
                and all(
                    abs(s["D_ps"] - t - s[k]) < 1e-5
                    for k, t in zip(
                        ("D_minus_first_ps", "D_minus_capture_ps"), clocks, strict=True
                    )
                ),
                "crossing arithmetic",
            )
    return stat


def read_waves(files, summary, arm, case):
    records = []
    total = 0
    for i in range(summary["chunks"]):
        item = files[BASE + f"{arm}-{i:03}.json"]
        block = unpack(json.loads(item))
        require(
            isinstance(block, str)
            and block.endswith("\n")
            and block.count("\n") == min(2000, summary["record"]["rows"] - total),
            "misordered samples",
        )
        records.append(block)
        total += block.count("\n")
    require(total == summary["record"]["rows"], "trace length")
    s = "".join(records)
    require(
        digest((json.dumps(s) + "\n").encode()) == summary["uncompressed_sha256"],
        "wrong time series",
    )
    points = run.sim.parse(s, summary["record"]["columns"])
    require(
        run.review(points, summary["model"]) == summary["observations"],
        "voltage replay",
    )
    del points
    independent.verify(s, summary, case)
    return total


def qualify(receipt, rows, forecast, corner, condition, files=None):
    require((corner, condition) in SAMPLES, "cell scope")
    archives.check(receipt, STAGE)
    members = integrity.bind(receipt)
    allowed = {"pilot.json"}
    reports = {}
    for arm, case in forecast["trials"].items():
        data = rows[arm + ".json"]
        record = accepted_fields(data, case, arm, corner, condition)
        allowed.add(f"aperture/{arm}.json")
        allowed.update(f"aperture/{arm}-{i:03}.json" for i in range(data["chunks"]))
        if files is not None:
            n = read_waves(files, data, arm, case)
            print(arm, n, "samples replayed", flush=True)
        reports[arm] = {
            "state": record["state"],
            "bits": record["bits"],
            "faults": record["wrong"],
            "arrival_relative_ps": [r["D_minus_capture_ps"] for r in record["signals"]],
            "delay_ps": [r["D_minus_first_ps"] for r in record["signals"]],
        }
    require(set(members) == allowed, "missing or unexpected evidence")
    return reports


def preserve(commit, run_id, corner, condition, forecast):
    receipt, files = archives.seal(run_id, commit, STAGE)
    names = [k + ".json" for k in predict.PERIODS]
    vals = {k: json.loads(files[BASE + k]) for k in names}
    reports = qualify(receipt, vals, forecast, corner, condition, files)
    dest = ROOT / corner / condition
    archives.retain(receipt, STAGE, files, names, prefix=BASE, root=dest)
    print(
        "Verified", corner, condition, digest((dest / (STAGE + ".json")).read_bytes())
    )
    for k, v in reports.items():
        print(k, v)


def read(locks, forecast, raw=False, fetch=False):
    trials = {}
    runs = set()
    for corner, condition in SAMPLES:
        key = corner + "/" + condition
        if key not in locks:
            continue
        path = ROOT / key
        require(
            digest((path / (STAGE + ".json")).read_bytes()) == locks[key],
            "different receipt",
        )
        values, receipt = archives.read(
            STAGE, [k + ".json" for k in predict.PERIODS], prefix=BASE, root=path
        )
        require(receipt["pin"]["run"] not in runs, "duplicated run")
        runs.add(receipt["pin"]["run"])
        files = archives.raw(receipt, STAGE, fetch) if raw or fetch else None
        trials[key] = qualify(receipt, values, forecast, corner, condition, files)
        print(key, "verified", flush=True)
    require(locks.keys() == trials.keys(), "unregistered studies")
    return trials


def score(case, cell, c):
    """Tight and baseline classifications must agree, with a valid control."""
    for k in ("wide", "initial", "center", "fine"):
        if k not in cell:
            return {"eligible": False, "reason": "missing " + k}
        if cell[k]["state"] != "qualified":
            return {"eligible": False, "reason": "failed " + k}
    a = cell["wide"]
    b = cell["initial"]
    if a["bits"] != [case["new"]] * 4 or a["bits"] != b["bits"]:
        return {"eligible": False, "reason": "wide guard"}
    worst = max(abs(x - y) for x, y in zip(a["delay_ps"], b["delay_ps"], strict=True))
    if worst > 5:
        return {
            "eligible": False,
            "reason": "initialization moved a crossing",
            "movement_ps": worst,
        }
    actual = cell["center"]["bits"]
    if actual != cell["fine"]["bits"]:
        return {"eligible": False, "reason": "unstable numerical classification"}
    correct = {
        m: [int(x == y) for x, y in zip(values, actual, strict=True)]
        for m, values in case["corner"][c]["bits"].items()
    }
    shifted = cell.get("shift")
    return {
        "eligible": True,
        "bits": actual,
        "matches": correct,
        "movement_ps": worst,
        "shifted": shifted["bits"]
        if shifted and shifted["state"] == "qualified"
        else None,
    }


def evaluate(trials, forecast):
    cells = {}
    for arm, case in forecast["trials"].items():
        for c in predict.VIEWS:
            sel = {
                key.split("/")[1]: z[arm]
                for key, z in trials.items()
                if key.startswith(c + "/")
            }
            cells[f"{arm}/{c}"] = score(case, sel, c)
    require(len(cells) == 6, "planned cells")
    complete = all(c + "/" + s in trials for c, s in SAMPLES)
    scores = None
    if complete:
        rows = [r for r in cells.values() if r["eligible"]]
        scores = {
            k: {
                "cells_of_6": sum(all(r["matches"][k]) for r in rows),
                "bits_of_24": sum(sum(r["matches"][k]) for r in rows),
            }
            for k in ("guarded", "arrival", "all_new")
        }
    return {
        "physical": False,
        "submitted": False,
        "decision": "HOLD",
        "evidence": PROTOCOL,
        "complete": complete,
        "eligible": sum(row["eligible"] for row in cells.values()),
        "cases": cells,
        "scores": scores,
        "prediction": digest(predict.BASE.read_bytes()),
        "observations": trials,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument(
        "--retain", nargs=4, metavar=("COMMIT", "RUN", "CORNER", "CONDITION")
    )
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    trial = predict.freeze()
    if a.retain:
        preserve(*a.retain, trial)
    else:
        table = json.loads((ROOT / "index.json").read_bytes())
        results = read(table, trial, a.raw, a.fetch)
        doc = evaluate(results, trial)
        target = ROOT / "outcomes.json"
        if a.write:
            with target.open("xb") as stream:
                stream.write(formatted(doc))
        require(target.read_bytes() == formatted(doc), "outcomes differ")
        print(
            "All entries present" if doc["complete"] else "Incomplete, withhold",
            doc["eligible"],
            "eligible",
            doc["scores"],
        )
