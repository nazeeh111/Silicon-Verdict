"""Independently score each held pair directly from the three sets of replies."""

import csv
import io
import json
from argparse import ArgumentParser

from asic.accumulator.study import unpack
from asic.recurrence import archives
from benchmark.product.sources import dump, need, sha
from manufacturing.comparison import CORNERS

from . import conditioned as source

DIR = source.coverage.OUTPUT / "mask"
CSV = DIR / "transfer.csv"


def decisions(row, cases, limits, raw=None):
    ref = cases["score"]
    low = []
    room = []
    k = ref["winner"]
    for corner, operating in row["status"].items():
        need(corner in CORNERS and len(operating) == 4, "matched condition")
        periods = []
        for i, h in enumerate(operating):
            need(h["status"] == "exact", "not matched")
            if raw is not None:
                body = raw[h["result"]]
                j = json.loads(body)
                (check,) = j["checks"]
                path = cases["rows"][i]
                desire = [
                    (term, wire, "v" if initial else "^")
                    for wire, initial, p, q in path["path"]
                    for term in (p, q)
                ]
                seen = [
                    (x["pin"], x["net"], x["sv_transition"])
                    for x in check["source_path"]
                ]
                need(
                    desire == seen
                    and check["source_clock"] == check["target_clock"] == "clk"
                    and check["target_clock_edge"]
                    == check["source_clock_edge"]
                    == "rise",
                    "incorrect directed wire order",
                )
            periods.append(h["required_fs"])
        good = periods[k * 2 : k * 2 + 2]
        slow = periods[(1 - k) * 2 : (1 - k) * 2 + 2]
        low.append(min(slow) - max(good))
        room.extend(p - limits[corner] for p in periods)
    need(
        set(row["status"]) == set(CORNERS) and len(low) == 3 and len(room) == 12,
        "missing lanes",
    )
    d = row["decision"]
    need(
        (d["signed_gap_fs"], d["minimum_clearance_fs"], d["prespecified_winner"])
        == (min(low), min(room), k),
        "orientation",
    )
    score = min(min(low), min(room))
    need(
        d["positive"] is (score > 0) and d["strict_25ps"] is (score > 50000),
        "threshold",
    )
    return min(low), min(room), score


def check(raw=False, fetch=False, write=False):
    doc = source.read("mask", raw, fetch)
    frozen = json.loads((DIR / "selected.json").read_bytes())
    stimuli = source.entries(frozen)
    received = None
    if raw or fetch:
        receipt = json.loads((DIR / "feedback-vectors.json").read_bytes())
        records = archives.raw(receipt, "feedback-vectors")
        decoded = unpack(json.loads(records[source.PREFIX + "clock.json"]))
        received = {sha(body.encode()): body for body in decoded.values()}
        need(
            received.keys()
            == {
                r["result"]
                for v in doc["rows"].values()
                for hits in v["status"].values()
                for r in hits
            },
            "query ledger",
        )
    fp = io.StringIO()
    table = csv.writer(fp, lineterminator="\n")
    table.writerow(
        [
            "entry",
            "launch",
            "bit",
            "u",
            "v",
            "q2",
            "winner",
            "sdf_fs",
            "lead_fs",
            "clearance_fs",
            "checked_fs",
            "sdf_clear",
            "conditional_clear",
            "joint",
        ]
    )
    totals = {k: [0] * 4 for k in ("target", "reference")}
    need(doc["rows"].keys() == stimuli.keys() and len(stimuli) == 27, "missing input")
    for key, r in sorted(stimuli.items()):
        value = doc["rows"][key]
        need(sha(dump(r)) == value["test"], "wrong input")
        lead, headroom, margin = decisions(value, r, frozen["controls_fs"], received)
        first, second, kind = key.split("/")
        k = r["score"]["winner"]
        old = r["score"]["score_fs"]
        x, y = old > 50000, margin > 50000
        group = "target" if kind == "target" else "reference"
        totals[group] = [
            a + b
            for a, b in zip(
                totals[group], [1, int(x), int(y), int(x and y)], strict=True
            )
        ]
        table.writerow(
            [
                key,
                r["launch"],
                r["bit"],
                r["u"],
                r["v"],
                r["q2"],
                [first, second][k],
                old,
                lead,
                headroom,
                margin,
                int(x),
                int(y),
                int(x and y),
            ]
        )
    body = fp.getvalue().encode()
    if write:
        with CSV.open("xb") as out:
            out.write(body)
    need(body == CSV.read_bytes(), "input margin table changed")
    print("Registered, SDF, conditional, joint", totals)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    for flag in ("raw", "fetch", "write"):
        cli.add_argument("--" + flag, action="store_true")
    a = cli.parse_args()
    check(a.raw or a.fetch, a.fetch, a.write)
