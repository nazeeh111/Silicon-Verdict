"""Freeze a correction using only the time residuals of the earlier six cases."""

import argparse
import gzip
import json
from decimal import Decimal
from fractions import Fraction as F
from statistics import median

from manufacturing.records import digest, formatted, require

from .. import receipts
from ..aperture import predict
from ..stored import check as stored
from . import protocol as p

LAW = "6439b7c528dd94137a737bddf06efc1c04380a19c94806adf95f946f7b014626"
LEARN = "c2a16293dc072972ccbe6f81925479ab165509ffccb2aace7fd54712db360acb"
LAUNCH = "290efd8f8ad51e18ce3bce3cd73d07477801d2bff410de2bbb8f0e87e63c8973"
TARGET = p.HERE / "correction.json"
LOCK = "bbb1a47881c99f2eb7fc5221c62735b61f9157c70f1a514300313d722e1d1b0f"


def launches():
    body = (p.HERE / "runs.json").read_bytes()
    require(digest(body) == LAUNCH, "wrong run table")
    ledger = json.loads(body)
    index = ledger["runs"]
    require(
        ledger["physical"] is ledger["approved"] is False
        and set(index)
        == {
            f"{task}/{c}/{s}"
            for task in p.LAYOUTS
            for c in p.VIEWS
            for s in p.CONDITIONS
        }
        and len({a["run"] for a in index.values()}) == 24
        and ledger["bound_inputs"]["bench/lineage/capture/frozen.json"] == p.LOCK,
        "experiment registration",
    )
    return index


def ratio(n):
    return [n.numerator, n.denominator]


def measured_fs(delay):
    """Round once in decimal, consistent with the published JSON observations."""
    return round(1000 * F(str(delay)))


def calibration():
    forecasts = json.loads(predict.BASE.read_bytes())
    data = (predict.HERE / "repaired/outcomes.json").read_bytes()
    require(
        digest(data) == LEARN and digest((p.HERE / "feedback.md").read_bytes()) == LAW,
        "altered training sample",
    )
    outcomes = json.loads(data)
    require(
        outcomes["complete"]
        and outcomes["strict"]["eligible"] == 6
        and outcomes["prediction"] == digest(predict.BASE.read_bytes())
        and outcomes["physical"] is False,
        "training conditions",
    )
    rows = {}
    for c in p.VIEWS:
        group = {}
        for a in p.ARMS:
            old = forecasts["trials"][a]
            estimate = old["corner"][c]
            obs = outcomes["observations"][c + "/center"][a]
            require(
                obs["strict"]["passes"] and obs["state"] == "qualified",
                "disallowed observation",
            )
            for lane, delay, guess in zip(
                old["lanes"],
                obs["arrival_relative_ps"],
                estimate["arrival_fs"],
                strict=True,
            ):
                at = measured_fs(delay)
                raw = F(estimate["period_ps"]) * 1000 + at
                require(guess > 0 and raw > 0, "nonpositive transit")
                group[a + "/" + str(lane)] = {
                    "raw_fs": guess,
                    "R_fs": at,
                    "transit": ratio(raw),
                    "scale": ratio(raw / guess),
                }
        rows[c] = group
    scales = {c: [F(*q["scale"]) for q in rows[c].values()] for c in p.VIEWS}
    require(all(len(z) == 8 for z in scales.values()), "wrong weights")
    scales["pooled"] = [v for g in scales.values() for v in g]
    support = {k: median(v) for k, v in scales.items()}
    return rows, support


def model_point(qid, txt, signature, c):
    require(
        signature
        == {
            "corner": c,
            "sha256": digest(txt.encode()),
            "status": "exact",
            "type": "max",
        },
        "different timing query",
    )
    (row,) = json.loads(txt, parse_float=Decimal)["checks"]
    require(
        row["path_type"] == "max"
        and row["source_clock"] == row["target_clock"] == "clk",
        "timing direction",
    )
    x = (
        F(row["data_arrival_time"])
        - F(row["target_clock_path"][-1]["arrival"])
        - F(row["crpr"])
    ) * 10**15
    setup = F(row["margin"]) * 10**15
    require(
        x > 0 and abs(x + setup + 250000 + F(row["slack"]) * 10**15 - 20000000) < 10,
        "timing arithmetic",
    )
    return {"arrival_fs": round(x), "setup_fs": ratio(max(F(0), setup)), "query": qid}


def decide(old, new, period, row, scale):
    predicted = scale * row["arrival_fs"] - period
    return {
        "R_fs": ratio(predicted),
        "arrival": new if predicted <= 0 else old,
        "setup": new if predicted + F(*row["setup_fs"]) <= 0 else old,
    }


def predictions():
    launches()
    frozen = p.fixed()
    learning, scales = calibration()
    data = receipts.sources("stored")
    results = {}
    previous = {
        tuple(z["stimulus"])
        for z in json.loads(predict.BASE.read_bytes())["trials"].values()
    }
    for task, design in p.LAYOUTS.items():
        expected = receipts.read(
            data, stored.HERE / (design + "-timing.json"), design + "-timing.json"
        )
        with gzip.open(stored.HERE / (design + "-paths.json.gz")) as f:
            buf = f.read(32_000_000)
        require(
            digest(buf) == data.pop("audit/" + design + "-paths.json"),
            "different path instance",
        )
        rows = json.loads(buf)
        for a in p.ARMS:
            comparison = task + "_" + a
            case = frozen["forecasts"][comparison]
            require(tuple(case["stimulus"]) not in previous, "overlaps training")
            for c in p.VIEWS:
                probes = []
                trial = case["corner"][c]
                period = 1000 * F(trial["period_ps"])
                for lane in case["lanes"]:
                    key = expected["links"][f"{comparison}/stored/{c}/{lane}"]["max"]
                    point = model_point(key, rows[key], expected["results"][key], c)
                    choices = {
                        label: decide(case["old"], case["new"], period, point, v)
                        for label, v in (
                            ("baseline", F(1)),
                            ("pooled", scales["pooled"]),
                            ("corner", scales[c]),
                        )
                    }
                    probes.append({"lane": lane, **point, "models": choices})
                results[comparison + "/" + c] = {
                    "period_fs": ratio(period),
                    "lanes": probes,
                }
    require(not data and len(results) == 12, "partial table")
    return {
        "plan": LAW,
        "inputs": p.LOCK,
        "training": LEARN,
        "issued": LAUNCH,
        "records": learning,
        "scales": {k: ratio(v) for k, v in scales.items()},
        "predictions": results,
        "physical": False,
        "approved": False,
        "evidence": "reduced_circuit_forecast",
    }


def read():
    blob = TARGET.read_bytes()
    require(
        digest(blob) == LOCK and formatted(predictions()) == blob, "forecast changed"
    )
    return json.loads(blob)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issue", action="store_true")
    if parser.parse_args().issue:
        d = predictions()
        with TARGET.open("xb") as f:
            f.write(formatted(d))
    else:
        d = read()
    print(digest(TARGET.read_bytes()))
    print(
        "New forecasts",
        len(d["predictions"]),
        {k: float(F(*v)) for k, v in d["scales"].items()},
    )
