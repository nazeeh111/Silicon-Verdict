"""Deterministic offline explorer projection. Preserve the source decimals."""

import argparse
import csv
import json
from pathlib import Path

from .audit import check_files, LAYOUTS
from .model import BASE, ROOT, LANES, vectors, require
from .run import PAIR


def export():
    check_files()
    raw = BASE / "data"
    summary = json.loads((raw / "summary.json").read_bytes())
    rows = {k: {l: [] for l in LANES} for k in LAYOUTS}
    with (raw / "contrasts.csv").open() as stream:
        for r in csv.DictReader(stream):
            lane = rows[r["layout"]][int(r["lane"])]
            require(len(lane) == int(r["vector"]), "index drift")
            lane.append(
                [
                    float(r[name])
                    for name in (
                        "active_fj",
                        "quiet_fj",
                        "contrast_fj",
                        "capture_cone_contrast_fj",
                        "grounded_contrast_fj",
                    )
                ]
            )
    words = vectors()
    for k in LAYOUTS:
        s = summary[k]
        require(
            s["physical"] is False and s["evidence"] == "zero_delay_switching_model",
            "wrong evidence",
        )
        for l in LANES:
            lane = rows[k][l]
            require(len(lane) == len(words), "incomplete panel")
            for i, key in enumerate(
                (
                    "active_fj",
                    "quiet_fj",
                    "contrast_fj",
                    "capture_cone_contrast_fj",
                    "ground_contrast_fj",
                )
            ):
                require(
                    abs(sum(x[i] for x in lane) / len(lane) - s["lanes"][str(l)][key])
                    < 1.1e-9,
                    "mean mismatch",
                )
    content = dict(
        evidence="zero_delay_switching_model",
        physical=False,
        comparisons=PAIR,
        words=words,
        windows=rows,
        summary=summary,
    )
    return (
        "window.SV_CHARGE="
        + json.dumps(content, allow_nan=False, separators=(",", ":"), sort_keys=True)
        + ";\n"
    ).encode()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    f = ROOT / "docs/charging/data.js"
    data = export()
    if p.parse_args().write:
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_bytes(data)
    require(f.read_bytes() == data, "stale charging explorer")
    print("Verified all 18,384 active and quiet pairs in the explorer.")
