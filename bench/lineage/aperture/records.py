"""Independently replay the electrical traces against the frozen model inputs."""

import argparse
import json
from math import isfinite

from asic.accumulator.study import unpack
from asic.recurrence import archives
from characterization.transient import integrity
from manufacturing.records import digest, formatted, require

from . import decks, independent, predict, prime, waveform
from . import simulate as run

STAGE = "transient-aperture"
ROOT = predict.HERE / "records"
BASE = integrity.PREFIX + "aperture/"
SAMPLES = tuple(
    (corner, condition) for corner in predict.VIEWS for condition in run.CONDITIONS
)
PROTOCOL = "reduced_circuit_simulation"
INDEX = {
    STAGE: "c6e50d041d96dc1d53e2fc2939d9cd9533c1909929cae83ba4afab2ea38feb62",
    prime.STAGE: "06823990198949e2c5c3f159fa2409844c13a8e042f35dc16de52f94a6a5d19e",
}


def registered(stage, raw):
    require(stage in INDEX and digest(raw) == INDEX[stage], "unregistered waveforms")
    scheduled = {
        c + "/" + s
        for c, s in SAMPLES
        if stage == prime.STAGE or s in ("wide", "center", "fine")
    }
    rows = json.loads(raw)
    require(scheduled == rows.keys(), "partial archive")
    return rows


def regime(stage):
    require(stage in (STAGE, prime.STAGE), "unknown experiment")
    return (ROOT, decks) if stage == STAGE else (predict.HERE / "repaired", prime)


def accepted_fields(row, case, arm, corner, condition, stage=STAGE):
    reference = regime(stage)[1].inputs()[f"{arm}/{corner}/{condition}"]
    return checked_fields(row, case, arm, corner, condition, reference, 122)


def checked_fields(row, case, arm, corner, condition, reference, size):
    """The two experiments share this gate. Inputs and populations differ."""
    meta = row["model"]
    info = row["record"]
    stat = row["observations"]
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
        and stat["clocks"] == size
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


def unpack_traces(files, summary, arm, prefix=BASE):
    records = []
    total = 0
    for i in range(summary["chunks"]):
        item = files[prefix + f"{arm}-{i:03}.json"]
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
    return total, s


def read_waves(files, summary, arm, case):
    total, s = unpack_traces(files, summary, arm)
    points = run.sim.parse(s, summary["record"]["columns"])
    require(
        run.review(points, summary["model"]) == summary["observations"],
        "voltage replay",
    )
    limits = prime.document()["limits"][summary["model"]["corner"]]["pulse_width_ps"]
    extra = waveform.inspect(points, summary, case, limits)
    del points
    independent.verify(s, summary, case)
    return total, extra


def qualify(
    receipt, rows, forecast, corner, condition, files=None, stage=STAGE, extra=None
):
    require((corner, condition) in SAMPLES, "cell scope")
    archives.check(receipt, stage)
    members = integrity.bind(receipt)
    allowed = {"pilot.json"}
    reports = {}
    require(extra is not None or files is not None, "missing strict readout")
    for arm, case in forecast["trials"].items():
        data = rows[arm + ".json"]
        record = accepted_fields(data, case, arm, corner, condition, stage)
        allowed.add(f"aperture/{arm}.json")
        allowed.update(f"aperture/{arm}-{i:03}.json" for i in range(data["chunks"]))
        if files is not None:
            n, diagnostic = read_waves(files, data, arm, case)
            print(arm, n, "samples replayed", flush=True)
            if extra is not None:
                require(diagnostic == extra[arm], "changed strict voltage checks")
        else:
            diagnostic = extra[arm]
        require(
            diagnostic["clocks"] == 122
            and diagnostic["level_wires"] == 126
            and diagnostic["passes"] == (not diagnostic["issues"])
            and [x["bit"] for x in diagnostic["targets"]] == record["bits"]
            and (
                not diagnostic["passes"]
                or (
                    record["state"] == "qualified"
                    and diagnostic["width_violations"] == diagnostic["bad_clocks"] == 0
                    and diagnostic["pulse_intervals"] == 122 * 17
                    and all(x["clean"] for x in diagnostic["targets"])
                    and min(
                        diagnostic["preload_rail_margin"],
                        diagnostic["tail_rail_margin"],
                    )
                    >= 0
                    and diagnostic["tail_points"] >= 125
                )
            ),
            "inconsistent waveform check",
        )
        if stage == STAGE:
            require(
                record["state"] == "unqualified"
                and ["clk", "clock"] in record["wrong"]
                and diagnostic["input"]["post_command"] == [0, 1, 0, 1, 0],
                "original clock fault missing",
            )
        reports[arm] = {
            "strict": diagnostic,
            "state": record["state"],
            "bits": record["bits"],
            "faults": record["wrong"],
            "arrival_relative_ps": [r["D_minus_capture_ps"] for r in record["signals"]],
            "delay_ps": [r["D_minus_first_ps"] for r in record["signals"]],
        }
    require(set(members) == allowed, "missing or unexpected evidence")
    return reports


def preserve(commit, run_id, corner, condition, forecast, stage=STAGE):
    require((corner, condition) in SAMPLES, "unknown case")
    receipt, files = archives.seal(run_id, commit, stage)
    names = [k + ".json" for k in predict.PERIODS]
    vals = {k: json.loads(files[BASE + k]) for k in names}
    reports = qualify(receipt, vals, forecast, corner, condition, files, stage)
    dest = regime(stage)[0] / corner / condition
    if not (dest / (stage + ".json")).exists():
        archives.retain(receipt, stage, files, names, prefix=BASE, root=dest)
    else:
        stored, prior = archives.read(stage, names, prefix=BASE, root=dest)
        require(prior == receipt and stored == vals, "would replace original evidence")
    strict = formatted({k: v["strict"] for k, v in reports.items()})
    side = dest / "waveform.json"
    if not side.exists():
        with side.open("xb") as f:
            f.write(strict)
    require(side.read_bytes() == strict, "different waveform findings")
    print(
        "Verified",
        corner,
        condition,
        digest((dest / (stage + ".json")).read_bytes()),
        digest(strict),
    )
    for k, v in reports.items():
        print(
            k,
            v["state"],
            v["bits"],
            len(v["faults"]),
            "issues",
            v["strict"]["bad_clocks"],
            "clock faults",
            v["strict"]["width_violations"],
            "width violations",
        )


def read(locks, forecast, raw=False, fetch=False, stage=STAGE):
    trials = {}
    runs = set()
    for corner, condition in SAMPLES:
        key = corner + "/" + condition
        if key not in locks:
            continue
        path = regime(stage)[0] / key
        controls = (path / "waveform.json").read_bytes()
        require(
            [digest((path / (stage + ".json")).read_bytes()), digest(controls)]
            == locks[key],
            "different receipt",
        )
        values, receipt = archives.read(
            stage, [k + ".json" for k in predict.PERIODS], prefix=BASE, root=path
        )
        require(receipt["pin"]["run"] not in runs, "duplicated run")
        runs.add(receipt["pin"]["run"])
        files = archives.raw(receipt, stage, fetch) if raw or fetch else None
        trials[key] = qualify(
            receipt,
            values,
            forecast,
            corner,
            condition,
            files,
            stage,
            json.loads(controls),
        )
        print(stage, key, "verified", flush=True)
    require(locks.keys() == trials.keys(), "unregistered studies")
    return trials


def convergence(a, b):
    left, right = a["delay_ps"], b["delay_ps"]
    require(
        len(left) == len(right) == 4 and all(isfinite(x) for x in left + right),
        "incomplete crossing comparison",
    )

    def order(t):
        return [(t[i + 2] > t[i]) - (t[i + 2] < t[i]) for i in range(2)]

    return {
        "signs": [order(left), order(right)],
        "movement_ps": [abs(x - y) for x, y in zip(left, right, strict=True)],
    }


def score(case, cell, c, strict=False):
    """Tight and baseline classifications must agree, with a valid control."""
    for k in ("wide", "initial", "center", "fine"):
        if k not in cell:
            return {"eligible": False, "reason": "missing " + k}
        if cell[k]["state"] != "qualified":
            return {"eligible": False, "reason": "failed " + k}
        if strict and not cell[k]["strict"]["passes"]:
            return {"eligible": False, "reason": "waveform " + k}
    a = cell["wide"]
    b = cell["initial"]
    if a["bits"] != [case["new"]] * 4 or a["bits"] != b["bits"]:
        return {"eligible": False, "reason": "wide guard"}
    init = convergence(a, b)
    probe = convergence(cell["center"], cell["fine"])
    if init["signs"][0] != init["signs"][1]:
        return {
            "eligible": False,
            "reason": "initialization changed the order",
            "initialization": init,
            "integration": probe,
        }
    worst = max(init["movement_ps"])
    if worst > 5:
        return {
            "eligible": False,
            "reason": "initialization moved a crossing",
            "initialization": init,
            "integration": probe,
            "movement_ps": worst,
        }
    actual = cell["center"]["bits"]
    if actual != cell["fine"]["bits"]:
        return {
            "eligible": False,
            "reason": "unstable numerical classification",
            "initialization": init,
            "integration": probe,
        }
    correct = {
        m: [int(x == y) for x, y in zip(values, actual, strict=True)]
        for m, values in case["corner"][c]["bits"].items()
    }
    shifted = cell.get("shift")
    return {
        "eligible": True,
        "initialization": init,
        "integration": probe,
        "bits": actual,
        "matches": correct,
        "movement_ps": worst,
        "shifted": shifted["bits"]
        if shifted
        and shifted["state"] == "qualified"
        and (not strict or shifted["strict"]["passes"])
        else None,
    }


def evaluate(trials, forecast, strict=False):
    cells = {}
    for arm, case in forecast["trials"].items():
        for c in predict.VIEWS:
            sel = {
                key.split("/")[1]: z[arm]
                for key, z in trials.items()
                if key.startswith(c + "/")
            }
            cells[f"{arm}/{c}"] = score(case, sel, c, strict)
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
    p.add_argument("--prime", action="store_true")
    a = p.parse_args()
    trial = prime.program()
    stage = prime.STAGE if a.prime else STAGE
    root = regime(stage)[0]
    if a.retain:
        preserve(*a.retain, trial, stage)
    else:
        table = registered(stage, (root / "index.json").read_bytes())
        results = read(table, trial, a.raw, a.fetch, stage)
        doc = evaluate(results, trial)
        strict = evaluate(results, trial, True)
        doc["strict"] = {k: strict[k] for k in ("cases", "scores", "eligible")}
        doc["stage"] = stage
        require(
            strict["eligible"] <= doc["eligible"]
            and (a.prime or (not doc["complete"] and not doc["eligible"])),
            "invalid promotion",
        )
        target = root / "outcomes.json"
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
