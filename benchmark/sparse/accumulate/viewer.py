"""Export the complete prospective timing panel and the attaining perturbations."""

import argparse
import csv
import json
import zlib
from fractions import Fraction
from pathlib import Path

from ..program import canonical, need, sha
from . import envelopes as E
from . import placement as P
from . import sensitivity as S
from .learn import COLUMNS

OUT = Path(__file__).resolve().parents[3] / "docs/choice/data.js"
# 7 plotting units per quarter-fs, keeping the first panel tie exact.
TICK = 7
PER_PS = TICK * S.PS


def sheet(file):
    with (P.ROOT / file).open(newline="") as f:
        return list(csv.DictReader(f))


def record(name):
    return json.loads((P.ROOT / name).read_bytes())


def path(segment):
    signs = "".join("+" if x == 1 else "-" for x in segment["signs"])
    need(all(x in (-1, 1) for x in segment["signs"]), "bad error sign")
    return [
        segment["start"] * TICK,
        segment["stop"] * TICK,
        segment["base"] * TICK,
        segment["slope"],
        signs,
    ]


def project():
    summary = record("summary.json")
    need(
        summary["scope"] == "full"
        and summary["complete_tasks"] == 24
        and summary["sources"] == 190
        and summary["predictions"] == P.PREDICTION
        and summary["freeze"] == P.FROZEN
        and summary["physical"] is summary["approved"] is False,
        "evidence class",
    )
    for name in ("tasks.csv", "timing.csv", "intervals.csv", "pairs.csv"):
        need(
            sha(P.ROOT / name) == summary["uncompressed_sha256"][name], "stale " + name
        )
    curves = E.data()
    need(canonical(curves) == zlib.decompress(E.FILE.read_bytes()), "changed envelope")
    rows = sheet("timing.csv")
    tasks = {}
    for r in sheet("tasks.csv"):
        t = r["task"]
        menu = {}
        for m in rows:
            if m["task"] != t:
                continue
            k = m["job"].removeprefix(t + "-")
            need(
                k not in menu and m["status"] == "complete" and not m["issues"],
                "task incomplete",
            )
            menu[k] = {
                "period": [int(m[x]) for x in COLUMNS],
                "aliases": m["labels"].split(),
                "mapped": int(m["mapped_fs"]),
                "map": m["map"],
                "ticks": int(m["ticks"]),
            }
        votes = {k: r[k].removeprefix(t + "-") for k in summary["policies"]}
        need(all(v in menu for v in votes.values()), "unknown policy choice")
        tasks[t] = {
            "menu": menu,
            "votes": votes,
            "oracle": int(r["oracle_fs"]),
            "delta": int(r["mapped_minus_fitted_fs"]),
        }
    changed = {
        k for k, v in tasks.items() if v["votes"]["mapped"] != v["votes"]["fitted"]
    }
    paths = {}
    root = {}
    for k in S.PARTITIONS:
        key = "source-" + k
        panel = curves["paths"][key]
        need(panel.keys() == changed, "sensitivity scope")
        paths[k] = {
            t: {name: [path(seg) for seg in series] for name, series in bounds.items()}
            for t, bounds in panel.items()
        }
        value = Fraction(curves["first_mean_zero"][key]["radius_ps"]) * PER_PS
        need(value.denominator == 1, "inexact crossing")
        root[k] = int(value)
    return {
        "version": 1,
        "physical": False,
        "approved": False,
        "source": curves["summary"],
        "freeze": P.FROZEN,
        "ticks": PER_PS,
        "through": E.LAST * TICK,
        "policies": summary["policies"],
        "tasks": tasks,
        "paths": paths,
        "tie": root,
        "columns": COLUMNS,
        "settings": S.PARTITIONS,
        "pairs": summary["pairs"],
        "omissions": summary["leave_out"],
    }


def run(write):
    data = project()
    value = b"globalThis.SV_CHOICES=" + canonical(data).strip() + b";\n"
    if write and not OUT.exists():
        OUT.parent.mkdir(parents=True, exist_ok=True)
        with OUT.open("xb") as f:
            f.write(value)
    need(value == OUT.read_bytes(), "stale explorer data")
    print(sha(OUT), len(value), len(data["tasks"]), "tasks", data["tie"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--write", action="store_true", help="create the absent browser data file"
    )
    run(p.parse_args().write)
