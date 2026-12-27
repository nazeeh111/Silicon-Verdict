"""Construct an offline signed-filter explorer from fixed forecasts and observations."""

import argparse
import csv
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

from ...program import need, sha
from .. import frame
from .decision import METHODS

HOME = Path(__file__).resolve().parent
ROOT = HOME.parent
TARGET = HOME.parents[3] / "docs/polarity/data.js"
INPUTS = {
    "records/timing.csv": "a25d419d3b24d1555ace4b82da79be529251b472cd3936e292bc27f958bfbd00",
    "remaining/records/timing.csv": "aa2083d7a57963582701cc9c34fb47aa5fb70fba6ea3e3157c12187105bc7366",
    "consensus/records/timing.csv": "99e2a089d3700fd93fcdd8bcc0f9c6ec380ba8e5328bf3760c4a1718b29b2fde",
    "consensus/records/census.csv": "9b05924c924d5addf53b2591b859c933f8e25ce3c898ea94500def85475a98e1",
    "consensus/records/comparisons.csv": "9662662e5a93ae60b9687956f8ea330475899fcf916b4260c335f908635e6713",
    "consensus/pairs.csv": "8c1bc8788d492c9520aecbfa847bb437c35423e89bd19f2e3ed2562278db10a1",
    "consensus/records/tasks.csv": "6180e6d38eb8ff43bb5757c84333a2ff74d17f4228889899439ada04ebedbe0c",
    "consensus/ordering/thresholds.json": "3fd1cf366d2b574ef24098ab658b03069a5df146cd392eb92382b9eb3e8353f7",
}
SOURCE = "c7371b72fb9c19c528f8e7bdc3ccb845a0e6dd49"
RULES = ("mapped", "agreement", "arithmetic", "filter", "pooled")
ORDERS = ("reference", "simulation", "margin", "scenarios")
CORNERS = tuple(
    f"{p}_{side}_fs" for p in ("tt", "ss", "ff") for side in ("left", "right")
)


def read(name, fields):
    path = ROOT / name
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    data = {tuple(row[f] for f in fields): row for row in rows}
    need(len(data) == len(rows), "duplicate record")
    return data


def timing():
    tables = {}
    for group, folder in (
        ("pilot", ""),
        ("selective", "remaining/"),
        ("consensus", "consensus/"),
    ):
        tables[group] = {
            key[0]: row
            for key, row in read(folder + "records/timing.csv", ["job"]).items()
        }
    tasks = {}
    used = set()
    screen = read("consensus/records/tasks.csv", ["task"])
    for (key,), r in sorted(read("consensus/records/census.csv", ["task"]).items()):
        group = r["study"]
        need(r["state"] == "complete", "incomplete census")
        if group == "consensus":
            need(
                screen[key,]["scenarios"] == screen[key,]["mapped"] == r["mapped"],
                "scenario disagreement",
            )
        labels = {}
        for method in METHODS:
            job = key + "-" + method
            c = tables[group][job]
            need(
                job not in used and c["task"] == key and not c["issues"],
                "unqualified case",
            )
            used.add(job)
            if group == "consensus":
                earlier = tables["selective"][job]
                need(
                    earlier["state"] == "skipped"
                    and all(
                        earlier[f] == c[f]
                        for f in ("source", "map", "mapped_fs", "ticks")
                    ),
                    "prior overlap",
                )
            labels[method] = {
                "hash": c["map"],
                "limits": int(c["mapped_limit_violations"]),
                "ticks": int(c["ticks"]),
                "mapped": int(c["mapped_fs"]),
                "fs": [int(c[col]) for col in CORNERS],
                "loss": int(c["loss_fs"]),
            }
        best = list(map(min, zip(*(v["fs"] for v in labels.values()), strict=True)))
        for v in labels.values():
            need(
                v["loss"] == max(a - b for a, b in zip(v["fs"], best, strict=True)),
                "loss",
            )
        votes = {k: r[k].removeprefix(key + "-") for k in RULES}
        need(
            all(
                r[k] == key + "-" + m and int(r[k + "_fs"]) == labels[m]["loss"]
                for k, m in votes.items()
            ),
            "ballot",
        )
        a, b = key[1:].split("v")
        tasks[key] = {
            "group": group,
            "coeff": frame.coefficients(int(a), int(b)),
            "candidates": labels,
            "votes": votes,
        }
    need(
        len(tasks) == 64
        and len(used) == 640
        and len({v["hash"] for t in tasks.values() for v in t["candidates"].values()})
        == 627
        and Counter(v["group"] for v in tasks.values())
        == {"pilot": 16, "selective": 11, "consensus": 37},
        "incomplete task coverage",
    )
    return tasks


def nominations(tasks):
    fields = ("task", "first", "second")
    frozen = read("consensus/pairs.csv", fields)
    final = read("consensus/records/comparisons.csv", fields)
    result = []
    for key, t in tasks.items():
        if t["group"] != "consensus":
            continue
        for a, b in combinations(t["candidates"], 2):
            pred = frozen[key, a, b]
            row = final[key, a, b]
            need(
                all(
                    pred[k] == row[k]
                    for k in ORDERS + ("predicted_reversals", "opposed")
                ),
                "changed shortlist",
            )
            left, right = t["candidates"][a], t["candidates"][b]
            x = left["mapped"] - right["mapped"]
            y = max(left["fs"][:2]) - max(right["fs"][:2])
            need(
                abs(x) == int(pred["margin_fs"])
                and int(row["delta_mapped_fs"]) == x
                and int(row["delta_typical_fs"]) == y
                and int(row["reversal"]) == int(x * y < 0)
                and int(row["tie"]) == int(x * y == 0)
                and int(row["large_reversal"])
                == int(x * y < 0 and min(abs(x), abs(y)) > 50000),
                "changed result",
            )
            names = {m: int(row[m]) for m in ORDERS if int(row[m]) > 0}
            result.append(
                [
                    key,
                    a,
                    b,
                    int(pred["predicted_reversals"]),
                    names,
                    int(row["first_per_map"]),
                ]
            )
    need(len(frozen) == len(final) == len(result) == 1665, "pair count")
    return result


def generate():
    need(
        len(INPUTS) == 8 and all(sha(ROOT / f) == h for f, h in INPUTS.items()),
        "input drift",
    )
    order = json.loads((HOME / "ordering/thresholds.json").read_bytes())
    need(
        order["physical"] is False
        and order["approved"] is False
        and order["cap_fs"] == 25000,
        "evidence class",
    )
    tasks = timing()
    data = {
        "source": SOURCE,
        "physical": False,
        "approved": False,
        "tasks": tasks,
        "pairs": nominations(tasks),
        "models": {k: v["summary"] for k, v in order["models"].items()},
        "inputs": INPUTS,
    }
    return (
        "globalThis.SV_POLARITY="
        + json.dumps(data, ensure_ascii=True, separators=(",", ":"))
        + ";\n"
    ).encode("ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    buf = generate()
    if parser.parse_args().write and not TARGET.exists():
        TARGET.parent.mkdir(parents=True, exist_ok=True)
        with TARGET.open("xb") as out:
            out.write(buf)
    need(TARGET.read_bytes() == buf, "viewer out of date")
    print(TARGET, len(buf), sha(TARGET))
