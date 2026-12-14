"""Recheck each input threshold and the 108 transistor traces, including failures."""

import argparse
import json
import statistics
from collections import Counter

from characterization.transient import integrity as i
from manufacturing.records import digest, require

from . import pad, trace
from . import references as ref

IDENTITY = "e25601707a0123e12adb9211d39bb95af780f7a4d22474b23905b13e311b7b91"


def load(raw=False, fetch=False):
    require(
        digest((trace.HOME / "transient-pad.json").read_bytes()) == IDENTITY,
        "pad revision",
    )
    values, receipt = trace.archives.read(
        "transient-pad", ["pads.json"], prefix=i.PREFIX, root=trace.HOME
    )
    files = i.bind(receipt)
    study = values["pads.json"]
    i.versions(study["tools"])
    require(
        study["physical"] is study["approved"] is False
        and study["schema"] == "sv-carrier-pad-1"
        and study["evidence"] == "pad_simulation"
        and study["plan"] == digest((ref.BASE / "pad.md").read_bytes())
        and study["libraries"] == digest(ref.PINS.read_bytes())
        and set(study["extra_models"]) == {"r3_cmc", "mosvar"},
        "IO claim",
    )
    cases = study["cases"]
    expected = {"pilot.json", "pads.json"}
    if raw:
        ref.verify(fetch)
        blobs = trace.archives.raw(receipt, "transient-pad", fetch)
    require(set(cases) == {pad.tag(*k) for k in pad.GRID}, "pad coverage")
    points = 0
    for k in pad.GRID:
        label = pad.tag(*k)
        row = cases[label]
        key, corner, slew, load = k
        require(row["case"] == list(k), "substituted condition")
        results = row["solvers"]
        for q in pad.SOLVE:
            f = label + "-" + q + ".json"
            expected.add(f)
            require(files[f] == results[q]["raw_sha256"], "unbound simulation " + f)
            if raw:
                case = json.loads(blobs[i.PREFIX + f])
                deck, cols = pad.deck(*k, q)
                require(
                    case["physical"] is case["approved"] is False
                    and case["evidence"] == "pad_simulation"
                    and case["case"] == list(k)
                    and case["quality"] == q,
                    "different model",
                )
                data = i.traces(case, cols, deck)
                points += len(data)
                require(
                    dict(pad.score(data, corner, slew), raw_sha256=files[f])
                    == results[q],
                    "waveform " + f,
                )
        reported = row["compare"]
        tab = (
            ref.grid(key, corner)[slew, load]
            if raw
            else {t: reported["liberty_fs"][t] for t in ref.COLUMNS}
        )
        require(pad.compare(results, tab) == reported, "wrong table or convergence")
    require(set(files) == expected, "unexpected files")
    if raw:
        print("Recomputed 108 decks and waveforms from", points, "rows.")
    return study


def summary(study):
    out = {}
    for revision in ref.RELEASES:
        cases = [v for v in study["cases"].values() if v["case"][0] == revision]
        valid = [c for c in cases if c["compare"]["status"] == "stable"]
        cols = {}
        for metric in (*ref.COLUMNS, "stretch_fs"):
            vals = [c["compare"]["transient_minus_table_fs"][metric] for c in valid]
            cols[metric] = (
                [min(vals), statistics.median(vals), max(vals)] if vals else None
            )
        out[revision] = {
            "counts": dict(Counter(c["compare"]["status"] for c in cases)),
            "worst_change_fs": max(
                (c["compare"].get("largest_shift_fs", 0) for c in cases), default=None
            ),
            "residual_range_fs": cols,
        }
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--raw", action="store_true")
    a = p.parse_args()
    print(summary(load(a.fetch or a.raw, a.fetch)))
