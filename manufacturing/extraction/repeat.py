"""Compare the intermediate and exported records separately. Never edit the originals."""

import argparse
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal, Inexact, localcontext
from pathlib import Path

from manufacturing.records import TOP, digest, formatted, require

from . import full, macro
from .probe import BUILD, HERE, probe, setup

TYPES = ("node ", "cap ", "equiv ", "substrate ", "port ", "merge ")


def match(source, candidate):
    """Return the full intermediate distinction. All other fields must agree."""

    def content(row):
        h = row["extraction_sha256"]
        c = row["ext_counts"]["cap"]
        require(
            re.fullmatch("[a-f0-9]{64}", h) and type(c) is int and c > 0,
            "intermediate format",
        )
        return {
            **row,
            "extraction_sha256": None,
            "ext_counts": {**row["ext_counts"], "cap": None},
        }

    require(
        content(source) == content(candidate), "different SPICE, geometry or control"
    )
    same = source == candidate
    require(
        same == (source["extraction_sha256"] == candidate["extraction_sha256"]),
        "inconsistent EXT change",
    )
    return {k: candidate[k] for k in ("extraction_sha256", "ext_counts")} | {
        "original_strict": same
    }


def check_panel(candidate):
    first = json.loads((HERE / "macro.json").read_bytes())
    rows = candidate["result"]
    require(
        candidate == macro.record(rows) and rows.keys() == first["result"].keys(),
        "different macro metadata",
    )
    results = {}
    for key, group in rows.items():
        require(set(group) == set(full.VARIANTS), "missing intervention")
        results[key] = {
            kind: match(first["result"][key][kind], row) for kind, row in group.items()
        }
    return results


def read(directory, receipt):
    with (directory / (TOP + ".ext")).open() as f:
        rows = sorted(s.rstrip("\r\n") for s in f if s.startswith(TYPES))
    require(
        digest(formatted(rows)) == receipt["extraction_sha256"]
        and Counter(s.split()[0] for s in rows) == receipt["ext_counts"],
        "incomplete EXT",
    )
    return Counter(rows)


def differences(first, second):
    common = first & second
    groups = [first - common, common, second - common]
    stats = {}
    for name, is_cap in (("caps", True), ("other", False)):
        stats[name] = [
            sum(n for s, n in rows.items() if s.startswith("cap ") == is_cap)
            for rows in groups
        ]
    signs = [Counter(), Counter()]
    amounts = defaultdict(Decimal)
    peak = Decimal(0)
    for i, rows in enumerate((groups[0], groups[2])):
        for line, n in rows.items():
            if not line.startswith("cap "):
                continue
            a, b, c = line.split()[1:]
            d = Decimal(c)
            require(d.is_finite(), "nonfinite EXT")
            peak = max(abs(d), peak)
            amounts[tuple(sorted([a, b]))] += d * n * (1 if i == 0 else -1)
            signs[i]["positive" if d > 0 else "negative" if d < 0 else "zero"] += n
    stats["signs"] = list(map(dict, signs))
    stats["max_abs_printed"] = str(peak)
    stats["touched_pairs"] = len(amounts)
    stats["changed_sums"] = sum(v != 0 for v in amounts.values())
    return stats


def rebuild(pdk):
    rc = setup(pdk)
    first = json.loads((BUILD / "macro.json").read_bytes())
    original = check_panel(first)
    runs = {}
    for name in full.MACROS:
        view = runs[name] = {}
        for kind, raw in macro.inputs(name).items():
            prev = BUILD / name / kind
            again = BUILD / "again" / name / kind
            anchor = first["result"][name][kind]
            row = probe(rc, raw, again, TOP)
            row["elements"] = dict(
                Counter(
                    x[0]
                    for x in (again / "circuit.spice").read_text().splitlines()
                    if x and x[0].isalpha()
                )
            )
            identity = match(anchor, row)
            require(
                (prev / "capacitors.json").read_bytes()
                == (again / "capacitors.json").read_bytes(),
                "SPICE file drift",
            )
            with localcontext() as ctx:
                ctx.prec = 80
                ctx.traps[Inexact] = True
                delta = differences(read(prev, anchor), read(again, row))
            case = {"first": original[name][kind], "second": identity, "delta": delta}
            view[kind] = case
            print(
                "EXT-PAIR",
                name,
                kind,
                json.dumps(case, sort_keys=True, separators=(",", ":")),
                flush=True,
            )
    summary = record(runs)
    (BUILD / "repeat.json").write_bytes(formatted(summary))
    print("EXT-RECEIPT", digest(formatted(summary)))


def record(runs):
    return {
        "mode": "duplicate_magic",
        "report": digest((HERE / "macro.json").read_bytes()),
        "plan": digest((HERE / "repeat.md").read_bytes()),
        "physical": False,
        "approval": False,
        "runs": runs,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdk", type=Path, default=Path("build/ihp"))
    p.add_argument("--duplicate", action="store_true")
    o = p.parse_args()
    data = (BUILD / "macro.json").read_bytes()
    outcomes = check_panel(json.loads(data))
    print(
        "SPICE 9/9 published records and control fields match. Strict intermediate matches:",
        sum(v["original_strict"] for r in outcomes.values() for v in r.values()),
    )
    for key in full.MACROS:
        for kind in full.VARIANTS:
            print("EXT-COMPARE", key, kind, outcomes[key][kind])
    if o.duplicate:
        rebuild(o.pdk)
