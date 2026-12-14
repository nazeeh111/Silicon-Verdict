"""Independently recover the fixed decisions from the sealed compiler tables."""

import csv
import io
import json
import re
from hashlib import sha256
from pathlib import Path

from .envelope import Trial, require

HERE = Path(__file__).resolve().parent
FIRST = HERE.parent / "unmapped" / "records"
SECOND = HERE.parent / "budget" / "records"
PLAN = "2ae6aab4231187fe433293f866e91e2309a1f65c41e99a0d078cf508623bda5f"
FRAME = "6eabab5b77adad417d8fb37a91df58eff70c7ee285ce8f2e926980b22488681e"
PRIOR = "afe542ea008a1a491069e7e884caecb67cef976ac4dad14a0e97a268646a5a0f"
DEVELOPMENT = "5ce45e2a0df8c7fcb866379cbe950876cb9115c8645c6eed91f842a831cec538"
METHODS = (
    "direct",
    "binary",
    "signed",
    "skew",
    "shared",
    "joint",
    "analytic",
    "learned",
    "digits",
)
ORDER = ("joint", "binary", "direct", "shared")
PAIRS = (
    ("pair_learned", "pair_conventional"),
    ("learned", "analytic"),
    ("learned", "signed"),
    ("learned", "mapped_fs"),
)


def hashed(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path, expected):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == expected, path.name + " drift")
    return json.loads(data)


def recover(csv_bytes, tasks, issued):
    reader = csv.DictReader(io.StringIO(csv_bytes.decode("utf-8")))
    require(len(reader.fieldnames) == len(set(reader.fieldnames)), "duplicate column")
    require(
        len(set(tasks)) == len(tasks) and set(tasks) == issued.keys(),
        "population drift",
    )
    panels = {t: {} for t in tasks}
    for row in reader:
        t, m = row["task"], row["method"]
        require(
            t in panels and m in METHODS and m not in panels[t] and None not in row,
            "duplicate or foreign job",
        )
        require(
            row["rtl"] == issued[t][m]["source"]
            and all(re.fullmatch("[a-f0-9]{64}", row[k]) for k in ("rtl", "mapped")),
            "identity drift",
        )
        require(row.get("complete", "True") == "True", "withhold incomplete contrast")
        for side in ("left", "right"):
            require(
                row[side + "_issues"] == "[]"
                and row[side] == row[side + "_tt"]
                and int(row[side]) > 0,
                "unqualified orientation",
            )
        require(
            int(row["target"]) == max(int(row[k]) for k in ("left", "right"))
            and int(row["mapped_fs"]) > 0,
            "wrong cost",
        )
        panels[t][m] = row
    for group in panels.values():
        require(group.keys() == set(METHODS), "incomplete panel")
        aliases = {}
        for row in group.values():
            values = tuple(row[k] for k in ("mapped", "mapped_fs", "left", "right"))
            for key in ("rtl", "mapped"):
                require(
                    aliases.setdefault((key, row[key]), values) == values,
                    "inconsistent aliases",
                )
    return panels


def choices(items, strategies=None):
    def fastest(labels):
        return min(labels, key=lambda k: int(items[k]["mapped_fs"]))

    result = {k: k for k in METHODS}
    result["mapped_fs"] = fastest(METHODS)
    if strategies is not None:

        def differs(m):
            return items[m]["rtl"] != items["signed"]["rtl"]

        chosen = next((m for m in ORDER if differs(m)), None)
        require(chosen is not None, "no distinct programs")
        for name, candidate in (("conventional", ORDER[0]), ("learned", "learned")):
            fallback = not differs(candidate)
            second = chosen if fallback else candidate
            require(
                strategies[name] == {"second": second, "fallback": fallback},
                "partner drift",
            )
            result["pair_" + name] = fastest(("signed", second))
    return result


def key(a, b):
    return a + "_vs_" + b


def design(panels, labels, contrasts):
    graphs = {}
    trials = {key(*pair): {} for pair in contrasts}
    differing = {k: {p: 0 for p in ("label", "rtl", "mapped")} for k in trials}
    totals = {"label": 0, "rtl": 0, "mapped": 0}
    for t, rows in panels.items():
        ids = list(dict.fromkeys(rows[m]["mapped"] for m in METHODS))
        names = [next(m for m in METHODS if rows[m]["mapped"] == d) for d in ids]
        costs = tuple(int(rows[m]["target"]) for m in names)
        graphs[t] = names
        for level in totals:
            totals[level] += (
                len(METHODS)
                if level == "label"
                else len({r[level] for r in rows.values()})
            )
        for a, b in contrasts:
            x, y = labels[t][a], labels[t][b]
            for level in totals:
                diff = x != y if level == "label" else rows[x][level] != rows[y][level]
                differing[key(a, b)][level] += int(diff)
            indices = [ids.index(rows[m]["mapped"]) for m in (x, y)]
            trials[key(a, b)][t] = Trial(costs, *indices)
    return {"representatives": graphs, "units": totals, "changes": differing}, trials
