"""Attest two same-job Magic runs, separately tracking strict and SPICE results."""

import json
import re
from decimal import Decimal

from manufacturing.records import digest, require

from . import full, repeat
from .probe import HERE

DIR = HERE / "duplicate"
MANIFEST = "88a8baac669b448ea111e758b95ab51beb46a61cba760c1ee04d435453e8c0a2"


def count(x):
    return type(x) is int and x >= 0


def delta(first, second, receipt):
    for label in ("caps", "other"):
        totals = receipt[label]
        require(len(totals) == 3 and all(map(count, totals)), "bad partition")
        for variant, boundary in ((first, totals[0]), (second, totals[2])):
            expected = sum(
                v
                for k, v in variant["ext_counts"].items()
                if (k == "cap") == (label == "caps")
            )
            require(expected == boundary + totals[1], "bad multiplicity")
    unmatched = []
    require(len(receipt["signs"]) == 2, "missing side")
    for kind, i in zip(receipt["signs"], (0, 2), strict=True):
        require(
            set(kind) <= {"positive", "negative", "zero"}
            and all(count(v) and v > 0 for v in kind.values())
            and sum(kind.values()) == receipt["caps"][i],
            "wrong signs",
        )
        unmatched.append(sum(kind.values()))
    touched = receipt["touched_pairs"]
    changed = receipt["changed_sums"]
    maximum = Decimal(receipt["max_abs_printed"])
    require(
        all(map(count, (touched, changed)))
        and 0 <= changed <= touched <= sum(unmatched)
        and bool(touched) == bool(sum(unmatched))
        and maximum.is_finite()
        and maximum >= 0,
        "endpoint census",
    )
    nonzero = sum(
        kind.get(k, 0) for kind in receipt["signs"] for k in ("positive", "negative")
    )
    require(bool(maximum) == bool(nonzero) and changed <= nonzero, "cap magnitude")
    match = first["extraction_sha256"] == second["extraction_sha256"]
    require(
        match == (sum(unmatched) + receipt["other"][0] + receipt["other"][2] == 0),
        "strict evidence",
    )
    return [int(match), *receipt["caps"], touched, changed]


def panel(first, record):
    cohort = repeat.check_panel(first)
    primary = (HERE / "macro.json").read_bytes()
    source = json.loads(primary)["result"]
    rows = record["runs"]
    require(
        record == repeat.record(rows) and set(rows) == set(full.MACROS),
        "duplicate scope",
    )
    out = {}
    for m in full.MACROS:
        require(set(rows[m]) == set(full.VARIANTS), "incomplete intervention")
        for k in full.VARIANTS:
            row = rows[m][k]
            left = cohort[m][k]
            right = row["second"]
            require(
                row["first"] == left and set(right) == set(left),
                "changed first receipt",
            )
            require(
                repeat.match(
                    first["result"][m][k],
                    first["result"][m][k] | right_without_flag(right),
                )
                == right,
                "second receipt",
            )
            require(
                set(right["ext_counts"]) == set(source[m][k]["ext_counts"])
                and all(
                    count(v) and (key == "cap" or v == source[m][k]["ext_counts"][key])
                    for key, v in right["ext_counts"].items()
                ),
                "scope divergence",
            )
            out[m + "_" + k] = delta(left, right, row["delta"])
    return out


def right_without_flag(receipt):
    return {k: v for k, v in receipt.items() if k != "original_strict"}


def verify():
    raw = (DIR / "manifest.json").read_bytes()
    require(digest(raw) == MANIFEST, "wrong repeated experiment")
    meta = json.loads(raw)
    require(
        meta["path"] == ".github/workflows/metal-pex.yml"
        and meta["conclusion"] == "success"
        and re.fullmatch(
            r"https://github.com/nazeeh111/Silicon-Verdict/actions/runs/[0-9]+",
            meta["html_url"],
        )
        and meta["files"]
        == {
            "audit/" + f: digest(
                ((DIR if f in ("macro.json", "repeat.json") else HERE) / f).read_bytes()
            )
            for f in ("probe.json", "stack.json", "macro.json", "repeat.json")
        },
        "duplicate inventory",
    )
    first = json.loads((DIR / "macro.json").read_bytes())
    record = json.loads((DIR / "repeat.json").read_bytes())
    data = panel(first, record)
    require(
        len(data) == 9
        and [sum(row[i] for row in data.values()) for i in range(6)]
        == [0, 856, 8911832, 841, 1292, 1292],
        "duplicate matrix",
    )
    require(
        all(
            x["delta"]["other"][0] == x["delta"]["other"][2] == 0
            and not x["first"]["original_strict"]
            for group in record["runs"].values()
            for x in group.values()
        ),
        "intermediate controls",
    )
    return data


if __name__ == "__main__":
    data = verify()
    print("Both passes reproduce all normalized exported capacitor entries.")
    print(
        "Strict match, first only, common, second only, endpoint pairs, changes after coalescing"
    )
    for k, v in data.items():
        print(k, *v)
