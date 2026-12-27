"""How much timing uncertainty can erase the eight-reversal advantage?"""

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

from benchmark.product.sources import put

from ....program import canonical, need, sha
from . import method

ROOT = Path(__file__).resolve().parent
SELECTION = ROOT.parent
OUTPUT = ROOT / "thresholds.json"
SOURCE = "be6781138d1b5708ddcf8d04b94e5462e66e2cfe"
FILES = {
    "records/timing.csv": "99e2a089d3700fd93fcdd8bcc0f9c6ec380ba8e5328bf3760c4a1718b29b2fde",
    "records/comparisons.csv": "9662662e5a93ae60b9687956f8ea330475899fcf916b4260c335f908635e6713",
    "records/summary.json": "565a75efd02fb2ed06cb02a1730c77f25beb47ae61e0867270294aeedba698fe",
    "pairs.csv": "8c1bc8788d492c9520aecbfa847bb437c35423e89bd19f2e3ed2562278db10a1",
}


def sample():
    need(all(sha(SELECTION / k) == v for k, v in FILES.items()), "census drift")
    signals = defaultdict(dict)
    chosen, keys = {}, {}
    with (SELECTION / "records/timing.csv").open(newline="") as src:
        for r in csv.DictReader(src):
            task, k = r["task"], r["job"]
            j = keys.setdefault(r["map"], k)
            val = int(r["mapped_fs"]), max(int(r["tt_left_fs"]), int(r["tt_right_fs"]))
            need(
                not r["issues"]
                and j == r["first"]
                and k not in chosen
                and signals[task].setdefault(j, val) == val,
                "inconsistent candidate",
            )
            chosen[k] = j
    weights = {task: Counter() for task in signals}
    with (SELECTION / "pairs.csv").open(newline="") as src:
        for row in csv.DictReader(src):
            w = int(int(row["scenarios"]) > 0) - int(int(row["margin"]) > 0)
            if not w:
                continue
            task = row["task"]
            a, b = sorted(chosen[task + "-" + row[k]] for k in ("first", "second"))
            need(a != b, "nominally tied map")
            weights[task][a, b] += w
    need(len(signals) == 37 and len(keys) == 361 and len(chosen) == 370, "wrong scope")
    return {k: (s, weights[k]) for k, s in sorted(signals.items())}


def compute():
    panels = sample()
    out = {}
    for model in method.MODELS:
        tasks = {k: method.table(points, w, model) for k, (points, w) in panels.items()}
        summary = method.report(tasks.values())
        need(summary["range_at_ps"]["0"] == [8, 8], "unexpected nominal score")
        out[model] = {"tasks": tasks, "summary": summary}
    return {
        "schema": "sv-reversal-bounds-1",
        "inputs": FILES,
        "source": SOURCE,
        "cap_fs": method.CAP,
        "physical": False,
        "approved": False,
        "status": "post_hoc",
        "models": out,
    }


def check(record=False):
    doc = compute()
    raw = canonical(doc)
    if record and not OUTPUT.exists():
        put(OUTPUT, raw)
    need(OUTPUT.read_bytes() == raw, "changed threshold table")
    for mode, d in doc["models"].items():
        s = d["summary"]
        print(mode, s["first_tie"], s["first_negative"], s["range_at_ps"])
    print(sha(raw), "HOLD")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    check(cli.parse_args().record)
