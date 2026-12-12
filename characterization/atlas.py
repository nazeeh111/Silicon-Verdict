"""Generate the static, offline data for the physical path viewer."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re

from library import ROOT, HERE, verify
from guard import strict
from receipts import validate
from shuttle import TOP, SHUTTLE
from timing import shapes

DEST = ROOT / "docs/paths/data.js"
EVIDENCE = HERE / "results"


def floorplan():
    file = SHUTTLE / "final/def" / (TOP + ".def")
    raw = file.read_text().split("COMPONENTS 5147 ;")[1].split("END COMPONENTS")[0]
    entries = re.findall(
        r"^    - (\S+) sg13cmos5l_(\w+) (?:\+ SOURCE \w+ )?\+ PLACED \( (\d+) (\d+) \) (N|FN|S|FS) ;",
        raw,
        re.M,
    )
    result = {}
    for name, kind, x, y, orientation in entries:
        if kind.startswith(("fill_", "decap_")):
            continue
        w, h = shapes()["sg13g2_" + kind]
        if h != 3.78 or name in result:
            raise ValueError("invalid placed cell")
        code = (
            1
            if "dfr" in kind
            else 2
            if "dlygate" in kind
            else 3
            if "clk" in name
            else 0
        )
        result[name] = [int(x), int(y), round(w * 1000), code, kind]
    if len(entries) != 5147 or sum(p[3] == 1 for p in result.values()) != 392:
        raise ValueError("incomplete placed population " + str(len(entries)))
    return result


def dataset():
    verify()
    validate("first")
    base = validate("sta") / "timing/opensta/shuttle"
    view = strict((EVIDENCE / "routed.json").read_text())["timing"]["shuttle"]
    timing = strict((EVIDENCE / "transitions.json").read_text())
    packet = strict((EVIDENCE / "forecast.json").read_text())
    labels = strict((base / "registers.json").read_text())
    placed = floorplan()
    blocks = list(placed.values())
    k = {name: i for i, name in enumerate(placed)}
    selected = set()

    def ids(names):
        selected.update(names)
        return [k[name] for name in names]

    pieces = {}
    for corner, r in view.items():
        reports = strict((base / corner / "reg_max.json").read_text())["checks"]
        data = {}
        for n, pred in r["periods_ps"].items():
            paths = [
                p
                for p in reports
                if labels[p["endpoint"][:-2]] == f"capture_{int(n):02d}"
            ]
            worst = min(paths, key=lambda p: p["slack"])
            if (
                len(paths) != 8
                or abs(pred - (20000 - 1e12 * worst["slack"])) > 0.000501
            ):
                raise ValueError("wrong static path")
            path = []
            for stage in worst["source_path"]:
                if not path or path[-1] != stage["instance"]:
                    path.append(stage["instance"])
            row = timing["lanes"][n]
            witnesses = []
            for w in row["witnesses"][corner]:
                wrd = w["start"]
                end = w["stop"]
                witnesses.append(
                    dict(
                        path=ids(
                            [w["launch"]]
                            + [hop[0] for hop in w["hops"]]
                            + [w["capture"]]
                        ),
                        period=w["period_ps"],
                        operand=[wrd & 255, wrd >> 8, end & 255, end >> 8],
                        bit=w["bit"],
                        output=w["output_bit"],
                        edge=w["edge"],
                    )
                )
            data[n] = dict(
                period=pred,
                blocked=n in r["static_screen_reasons"],
                name=packet["lanes"][n].split("_")[-1],
                path=ids(path),
                witness=witnesses,
                certified=row["certified_changes"],
                total=row["output_bit_changes"],
            )
        pieces[corner] = dict(control=r["control_ps"], lanes=data)
    return dict(
        digest=packet["gds_sha256"],
        corners=pieces,
        cells=[b[:4] for b in blocks],
        labels={k[name]: [name, placed[name][4]] for name in sorted(selected)},
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    data = dataset()
    s = (
        "window.SV_PATHS = "
        + json.dumps(data, separators=(",", ":"), allow_nan=False)
        + ";\n"
    )
    if a.check:
        if DEST.read_text() != s:
            raise ValueError("stale viewer")
    else:
        DEST.parent.mkdir(parents=True, exist_ok=True)
        DEST.write_text(s)
    print(
        len(data["cells"]),
        "active-component locations,",
        len(data["labels"]),
        "path cells",
    )
