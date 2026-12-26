"""Build an offline data file directly from the frozen menu and compact reports."""

import argparse
import csv
import json

from ..program import canonical, sha
from . import audit, diagnostics, fanout
from .certificate import check

HERE = audit.HERE
OUT = HERE.parents[2] / "docs/filters/data.js"


def generate():
    base = HERE / "records"
    check(sha(HERE / "predictions.json") == audit.SETS["fir"][-1], "wrong freeze")
    choices = json.loads((HERE / "predictions.json").read_bytes())["tasks"]
    maps = audit.reports(base, ["map-" + k for k in "abcd"])
    placed = audit.reports(base, "abcdefgh")
    timing = audit.table(base / "timing.csv", "job")
    decisions = audit.table(base / "tasks.csv", "task")
    stats = json.loads((base / "summary.json").read_bytes())
    check(
        stats["complete"] is True
        and not stats["qualification"]
        and not stats["physical"],
        "incomplete",
    )
    warnings = fanout.verify()
    post = diagnostics.panels()
    check(canonical(post) == diagnostics.TARGET.read_bytes(), "changed sensitivity")
    menus = {}
    for label, case in choices.items():
        result = decisions[label,]
        candidates = []
        for j in case["jobs"]:
            row = timing[j,]
            values = audit.timing(placed[j], maps[j], row, 34)
            candidates.append(
                {
                    "key": j.split("-")[1],
                    "periods": values,
                    "mapped": int(row["mapped_fs"]),
                    "loss": int(row["loss_fs"]),
                    "ticks": int(row["ticks"]),
                    "area": row["area_um2"],
                    "map": row["map"],
                    "fanout": warnings.get(j, {}),
                }
            )
        policies = {k: v["chosen"].split("-")[1] for k, v in case["votes"].items()}
        policies["conventional_oracle"] = result["conventional_oracle"].split("-")[1]
        check(
            all(result[k] == label + "-" + v for k, v in policies.items()),
            "altered selection",
        )
        menus[label] = {
            "coefficients": list(map(int, result["coefficients"].split())),
            "magnitude": int(result["family"]),
            "choices": policies,
            "candidates": candidates,
            "reference": case["samples"]["reference"],
            "stress": case["samples"]["stress"],
            "optimum": int(result["oracle_fs"]),
        }
    with (base / "intervals.csv").open(newline="") as f:
        intervals = [
            {
                "group": x["unit"] + "-" + x["settings"],
                "radius": int(x["radius_ps"]),
                "bounds": [int(x["sum_" + s + "_quarter_fs"]) for s in ("low", "high")],
            }
            for x in csv.DictReader(f)
        ]
    check(len(menus) == 64 and len(intervals) == 48, "lost data")
    data = {
        "physical": False,
        "approved": False,
        "timing_sha256": sha(base / "timing.csv"),
        "tasks": menus,
        "studies": post["panels"],
        "contexts": audit.COLUMNS,
        "overall": stats["overall"],
        "intervals": intervals,
        "roots": {k: z["tie"]["radius_ps"] for k, z in stats["roots"].items()},
    }
    return b"globalThis.SV_FILTERS=" + canonical(data).rstrip() + b";\n"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    write = p.parse_args().write
    buf = generate()
    if write and not OUT.exists():
        OUT.parent.mkdir(exist_ok=True)
        with OUT.open("xb") as f:
            f.write(buf)
    check(OUT.read_bytes() == buf, "different viewer data")
    print(OUT, len(buf), "bytes", sha(OUT))
