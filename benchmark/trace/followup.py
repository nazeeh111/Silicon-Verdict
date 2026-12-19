"""Separate matched repairs on the frozen test panel, never inputs to fitting."""

import argparse
import json
from copy import deepcopy
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import assess, margin, repair_read, selector

BASE = assess.HERE
OUT = BASE / "followup.json"
PIN = "adbe599ceccb5b572d0eac31cc1cbc351194bd80ee44eda9fae6dd11f400b7d6"


def stress(rows, report):
    require(
        report["scope"] == "evaluate" and report["physical"] is False, "wrong stage"
    )
    updates = deepcopy(rows)
    seen = set()
    for task, data in report["tasks"].items():
        require(data["input"] == updates[task]["basis"], "different parent")
        for marker, pair in data["reroutes"].items():
            m, s = marker.split("/")
            row = updates[task]["results"][m]["layouts"]
            require(
                pair["before"] == row[s] and row[s]["antenna"] > 0,
                "different antenna parent",
            )
            row[s] = pair["after"]
            seen.add((task, m, s))
    fix = json.loads((BASE / "margin.json").read_bytes())
    require(
        digest(formatted(fix)) == margin.LOCK and fix["physical"] is False,
        "margin input",
    )
    for s, pair in fix["pairs"].items():
        d = updates[margin.TASK]["results"][margin.METHOD]["layouts"]
        require(pair["initial"] == d[s], "unexpected margin parent")
        d[s] = pair["reroute"]
        seen.add((margin.TASK, margin.METHOD, s))
    flagged = {
        (t, m, k)
        for t, row in rows.items()
        for m, v in row["results"].items()
        for k, h in v["layouts"].items()
        if not h["clean"]
    }
    require(
        len(flagged) == 19 and len(seen) == 20 and flagged <= seen,
        "incomplete diagnostic",
    )
    detail = {}
    for tag in sorted({t for t, m, k in seen}):
        item = updates[tag]["results"]
        old = {k: selector.cost(d) for k, d in rows[tag]["results"].items()}
        new = {k: selector.cost(d) for k, d in item.items()}
        detail[tag] = {
            "all_pass": all(
                x["clean"] for d in item.values() for x in d["layouts"].values()
            ),
            "original_minima": sorted(
                k for k, v in old.items() if v == min(old.values())
            ),
            "repaired_minima": sorted(
                k for k, v in new.items() if v == min(new.values())
            ),
            "cost_changes": {k: new[k] - old[k] for k in new if new[k] != old[k]},
        }
    remaining = sum(
        not x["clean"]
        for task in updates.values()
        for impl in task["results"].values()
        for x in impl["layouts"].values()
    )
    return {
        "schema": "sv-antenna-followup-1",
        "physical": False,
        "approved": False,
        "retrospective": True,
        "raw_basis": assess.ROUTES,
        "timing": margin.LOCK,
        "antennas": report,
        "tasks": detail,
        "affected": len(seen),
        "flags_after": remaining,
    }


def recompute(path=None, raw=False, fetch=False):
    rows, _ = assess.read()
    if path:
        require(PIN is None and not OUT.exists(), "closed")
        repair = json.loads(path.read_bytes())
    else:
        content = OUT.read_bytes()
        require(digest(content) == PIN, "report drift")
        repair = json.loads(content)["antennas"]
    if fetch or raw:
        x = repair_read.audit(
            rows,
            {k: v["pin"] for k, v in repair["tasks"].items()},
            fetch,
            scope="evaluate",
        )
        require(x == repair, "different route observations")
        timing = json.loads((BASE / "margin.json").read_bytes())
        require(
            timing == margin.recover(timing["run"], timing["git"], fetch),
            "timing replay",
        )
    report = stress(rows, repair)
    body = formatted(report)
    if path:
        with OUT.open("xb") as f:
            f.write(body)
    require(body == OUT.read_bytes(), "inconsistent summary")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--capture", type=Path)
    a = parser.parse_args()
    r = recompute(a.capture, a.raw, a.fetch)
    print(
        "Follow-up",
        digest(formatted(r)),
        r["affected"],
        "touched",
        r["flags_after"],
        "remaining",
    )
    print(r["antennas"]["initial_violations"], r["antennas"]["period_change_fs"])
    for task, v in r["tasks"].items():
        print(task, v["original_minima"], v["repaired_minima"], v["all_pass"])
