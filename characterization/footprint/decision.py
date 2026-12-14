"""Count matched decisions only after applying each layout's veto."""

import csv
from io import StringIO

from manufacturing.comparison import ARMS
from manufacturing.records import require, formatted
from .study import BLOCKS, HERE
from .audit import audit


def combine(rows):
    require(
        len(
            {
                tuple(r[k] for k in ("pair", "a0", "b0", "a1", "b1", "bit", "order"))
                for r in rows
            }
        )
        == 1,
        "different stimuli or directions",
    )

    def low(*columns):
        values = [r[k] for r in rows for k in columns]
        return min(map(int, values)) if all(v != "" for v in values) else None

    return {
        "sdf_pair_only": low("sdf_pair_fs"),
        "sta_pair_only": low("sta_pair_fs"),
        "both_pair_only": low("sdf_pair_fs", "sta_pair_fs"),
        "sta": low("sta_pair_fs", "sta_reference_fs"),
        "sdf": low("sdf_pair_fs", "sdf_reference_fs"),
        "both": low(
            "sdf_pair_fs", "sdf_reference_fs", "sta_pair_fs", "sta_reference_fs"
        ),
    }


def passed(v):
    return v is not None and v > 50000


def summarize(data):
    rows = list(csv.DictReader(StringIO(data.decode())))
    out = {}
    for policy, names in [(n, [n]) for n in BLOCKS] + [("transfer", list(BLOCKS))]:
        mode = "common" if policy == "transfer" else "separate"
        by_pair = {}
        for key in ARMS:
            items = [
                r
                for r in rows
                if r["mode"] == mode and r["layout"] in names and r["pair"] == key
            ]
            require(
                sorted(r["layout"] for r in items) == sorted(names), "missing footprint"
            )
            by_pair[key] = combine(items)
        counts = {
            k: sum(passed(r[k]) for r in by_pair.values())
            for k in next(iter(by_pair.values()))
        }
        best = max(
            (r["both"] for r in by_pair.values() if r["both"] is not None), default=None
        )
        out[policy] = dict(
            scores_fs=by_pair,
            passes=counts,
            best_margin_fs=best,
            radius_supremum_fs=best / 2 if best is not None and best > 0 else None,
        )
    out["additional_decisions"] = (
        out[BLOCKS[1]]["passes"]["both"] - out[BLOCKS[0]]["passes"]["both"]
    )
    return formatted(out)


if __name__ == "__main__":
    answers = summarize(audit())
    require(answers == (HERE / "decision.json").read_bytes(), "decision drift")
    print(answers.decode())
