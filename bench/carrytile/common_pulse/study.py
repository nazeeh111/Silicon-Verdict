"""Generate the fixed E-panel experiment from archived endpoint timing estimates."""

import argparse
import json
from collections import Counter
from pathlib import Path

from bench.model import digest, require

from .. import selector
from .grid import make_grid

HERE = Path(__file__).resolve().parent
PLAN = "736ebe7edd97c024d15dff9b8251303102b1e0e050deaf2db4d309a82b0ec12c"
TABLE = "50f85a4924fee80706437636790894a6ad83d00dd30c9c28d1ee82452c81beca"
RECORD = HERE / "periods.json"


def projections():
    records = []
    for layout in selector.MODES:
        for corner in ("tt", "ff", "ss"):
            cfg = {"layout": layout, "corner": corner, "sample_count": 64}
            book = selector.forecasts(cfg)
            require(
                book["timing_sha256"] == TABLE and book["comparison_limit_fs"] == 50000,
                "reference model changed",
            )
            for name, item in book["cases"].items():
                lanes = sorted(item["lanes"], key=lambda row: row["method"])
                records.append({
                    "layout": layout,
                    "corner": corner,
                    "case": int(name),
                    "arm": item["arm"],
                    "inputs": [item[k] for k in ("a", "q", "carry")],
                    "bits": [lane["nominated"] for lane in lanes],
                    "threshold_fs": [lane["selected_fs"] for lane in lanes],
                    "eligibility": item["eligibility"],
                    "ordinal": item["ordinal"],
                })
    require(len(records) == 396, "incomplete panel")
    return records


def study():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "plan drift")
    rows = projections()
    summary = []
    for clock in (5, 10, 25, 50, 100, 250, 650):
        for model in (0, 25, 50):
            summary.append({
                "clock_ps": clock,
                "model_ps": model,
                "shared": make_grid(rows, clock, model, 1, 1),
                "closed": make_grid(rows, clock, model, 2, 2),
                "same_cases": make_grid(rows, clock, model, 2, 1),
            })
    return {
        "schema": "sv-common-period-study-1",
        "status": "HOLD",
        "device_tested": False,
        "approved": False,
        "evidence": "archived_asic_model",
        "plan_sha256": PLAN,
        "table_sha256": TABLE,
        "rows": rows,
        "scenarios": summary,
    }


def encode(doc):
    return (json.dumps(doc, separators=(",", ":"), sort_keys=True) + "\n").encode()


def print_summary(doc):
    for arm in ("targeted", "reference"):
        print(arm, sorted(Counter(
            "ranked" if r["ordinal"] else r["eligibility"]
            for r in doc["rows"] if r["arm"] == arm
        ).items()))
    print("clock  model  shared n/grid  closed n/grid  matched n/grid")
    for scenario in doc["scenarios"]:
        results = []
        for key in ("shared", "closed", "same_cases"):
            result = scenario[key]
            levels = result["levels_ps"]
            cost = len(levels) if levels is not None else "conflict"
            results.append(f'{len(result["admitted"])}/{cost}')
        print(scenario["clock_ps"], scenario["model_ps"], *results)
    print("No device evidence. HOLD.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    report = study()
    print_summary(report)
    data = encode(report)
    if args.write and not RECORD.exists():
        with RECORD.open("xb") as stream:
            stream.write(data)
    require(RECORD.read_bytes() == data, "planning record changed")
    print("Period study", len(data), digest(data))
