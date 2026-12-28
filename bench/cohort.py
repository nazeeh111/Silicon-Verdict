"""Analyze one SV1 die cohort at a single recorded operating condition."""

import argparse
from pathlib import Path

from . import study
from .model import digest, dumps, loads, require, sha


def analyze(action, frozen, runs):
    original = frozen.read_bytes()
    expected = study.validate_freeze(loads(original))
    check_scope(action, expected)
    f, records = study.load_campaign(frozen, runs)
    require(f == expected and sha(frozen) == digest(original), "changed prediction")
    return _report(action, f, records, runs, digest(original))


def check_scope(action, f):
    require(action in ("fit", "evaluate"), "unknown analysis")
    require(f["role"] != "prospective", "use the two-vehicle reader for a holdout")
    require(action != "fit" or f["role"] == "calibration", "not a calibration campaign")
    require(
        f["task"] == {str(k): "add" if k < 8 else "fir35" for k in study.LANES},
        "tasks differ from the SV1 oracle",
    )


def _report(action, f, records, runs, anchor):
    tiers = {"fixture": "fixture", "asic_prediction": "asic_silicon"}
    require(f["evidence"] in tiers, "wrong prediction evidence")
    condition = check_conditions(anchor, runs, records, tiers[f["evidence"]])
    if "clock_threshold_mv" in f:
        require(
            condition["clock_threshold_mv"] == f["clock_threshold_mv"],
            "different declared clock threshold",
        )
    records = sorted(records, key=lambda r: r["die_id"])
    result = {
        "schema": "sv-single-condition-v1",
        "evidence": "fixture" if f["evidence"] == "fixture" else "declared_asic_data",
        "role": f["role"],
        "prediction_sha256": anchor,
        "condition": condition,
        "independent_origin_verified": False,
        "authorizes_testing": False,
        "publishable_without_review": False,
    }
    if action == "fit":
        model = study.train(f, records)
        result["fit"] = model
        result["intervals_by_die"] = {
            r["die_id"]: model["included_by_die"].get(r["die_id"], 0) for r in records
        }
    else:
        result["groups"] = study.evaluate(f, records)
    return result


def check_conditions(anchor, runs, records, evidence):
    """Read condition fields from the same plan and setup bytes sealed at replay."""
    require(records, "empty campaign")
    dies = set()
    condition = None
    for folder, record in zip(runs, records, strict=True):
        plan = folder / "plan.json"
        setup = folder / "setup.json"
        plan_bytes, setup_bytes = plan.read_bytes(), setup.read_bytes()
        p, s = loads(plan_bytes), loads(setup_bytes)
        raw = folder / "raw.jsonl"
        with raw.open("rb") as stream:
            header = loads(stream.readline(1 << 20))["data"]
        require(
            header["plan_sha256"] == digest(plan_bytes)
            and header["setup_sha256"] == digest(setup_bytes)
            and header["prediction_sha256"] == anchor
            and sha(raw) == record["run_sha256"]
            and p["condition_id"] == record["condition"]
            and s["device_id"] == record["die_id"],
            "archive changed after replay",
        )
        require(s["evidence"] == evidence, "wrong archive evidence")
        die = record["die_id"].casefold()
        require(die not in dies, "repeated die")
        dies.add(die)
        current = {
            k: p[k]
            for k in (
                "condition_id",
                "voltage_mv",
                "temperature_c",
                "tolerance_mv",
                "tolerance_c",
            )
        }
        current["clock_threshold_mv"] = s["calibration"]["threshold_mv"]
        require(condition is None or current == condition, "mixed conditions")
        condition = current
    return condition


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("fit", "evaluate"))
    p.add_argument("frozen", type=Path)
    p.add_argument("runs", nargs="+", type=Path)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args(argv)
    data = dumps(analyze(args.action, args.frozen, args.runs)) + "\n"
    with args.out.open("x") as out:
        out.write(data)


if __name__ == "__main__":
    main()
