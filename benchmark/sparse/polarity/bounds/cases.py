"""Read the frozen choices and authenticated timing tables only for switches."""

import csv
import json
from pathlib import Path

from ...program import need, sha

ROOT = Path(__file__).resolve().parent
FIRST = ROOT.parent
SECOND = FIRST / "remaining"
COLS = tuple(f"{c}_{s}_fs" for c in ("tt", "ss", "ff") for s in ("left", "right"))
POLICIES = ("arithmetic", "filter", "pooled", "agreement")
SPLITS = ("initial", "remaining", "combined")
FILES = {
    "records/tasks.csv": "cab0579e4c03a0ccc480ec10e2e980481018720927c11faeceaa0cbaf4d0af75",
    "records/timing.csv": "a25d419d3b24d1555ace4b82da79be529251b472cd3936e292bc27f958bfbd00",
    "records/summary.json": "0c31599cb743627b74be2bbe1eecb9616c7a1a9b54057cfce4c127c377f76e99",
    "predictions.json": "1f80a9379906bc1f7d8c6dfd76aeed1631bc76f96786ded074313889e6c9ec0c",
    "remaining/records/tasks.csv": "5fecae3c78be66e3c52d1aa68630ae778464d6e37ec8bfa9f47b8e60e5c6f4a1",
    "remaining/records/timing.csv": "aa2083d7a57963582701cc9c34fb47aa5fb70fba6ea3e3157c12187105bc7366",
    "remaining/records/summary.json": "8b89b01cd9018eb9854e9ab08469527f70af8a6b5db29df10573a357739aeb93",
    "remaining/decisions.json": "d4d1404f1ecfa3dc377ae68e8e0e98279c703be309af8d779c63b6b7e95d6849",
}


def read_csv(root, name, key):
    d = {}
    with (root / "records" / name).open(newline="") as f:
        for row in csv.DictReader(f):
            need(row[key] not in d, "duplicate task or candidate")
            d[row[key]] = row
    return d


def load():
    need(all(sha(FIRST / k) == pin for k, pin in FILES.items()), "different study")
    splits = {}
    visited = set()
    for cohort, root, source, group in (
        ("initial", FIRST, "predictions.json", "tasks"),
        ("remaining", SECOND, "decisions.json", "cases"),
    ):
        ledgers = read_csv(root, "tasks.csv", "task")
        times = read_csv(root, "timing.csv", "job")
        votes = json.loads((root / source).read_bytes())[group]
        need(
            votes.keys() == ledgers.keys() and not visited & votes.keys(), "task scope"
        )
        visited.update(votes)
        entries = {p: {} for p in POLICIES}
        for k, ballot in sorted(votes.items()):
            row = ledgers[k]
            baseline = ballot["votes"]["mapped"]["chosen"]
            candidates = ballot["jobs"]
            status = row.get("state", row.get("status"))
            need(
                status in ("complete", "skipped") and row["mapped"] == baseline,
                "eligibility",
            )
            values = {}
            for j in candidates:
                line = times.pop(j)
                need(
                    line["task"] == k and line["map"] == ballot["maps"][j],
                    "wrong candidate",
                )
                if status == "skipped":
                    need(not any(line[c] for c in COLS), "invented observation")
                else:
                    values[j] = tuple(int(line[c]) for c in COLS)
            for policy in POLICIES:
                alternative = ballot["votes"][policy]["chosen"]
                need(alternative == row[policy], "substitution")
                if alternative == baseline:
                    need(row[policy + "_reduction_fs"] == "0", "nonzero identity")
                    continue
                need(
                    len(values) == len(candidates) == 10
                    and ballot["maps"][baseline] != ballot["maps"][alternative],
                    "unsupported change",
                )
                entries[policy][k] = (values, baseline, alternative, ballot["maps"])
        need(not times, "unexpected table rows")
        splits[cohort] = entries
    need(len(visited) == 64, "scope")
    splits["combined"] = {
        p: {**splits["initial"][p], **splits["remaining"][p]} for p in POLICIES
    }
    return splits
