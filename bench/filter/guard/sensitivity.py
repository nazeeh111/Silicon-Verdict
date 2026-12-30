"""Reanalyze two released sources. No sample is newly held out.

The reciprocal-frequency excerpt derives from Tim Strobel, DaRUS V1,
doi:10.18419/DARUS-5866, CC BY 4.0. All common scales are hypothetical.
"""

import argparse
import csv
import hashlib
import io
import json
import sys
from collections import defaultdict
from fractions import Fraction as Q
from pathlib import Path

import certify
import inspect_scale as reader

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import selected
import verify

M = 10**6
PROTOCOL = "8b366a58924546fbb51247a574613d76c4dbd8bb"
PLAN = "083a61e29f0da0f3f197434d62a0889c13c292521b5a0db88aa729dd49b6e66e"
HIST = "71e5da8752bfdf718556bb5d9fce879b31b44549c9dd5154580776f8037eb7aa"
SOURCE = HERE.parents[2] / "external/darus/data/test.csv"
OUTPUT = HERE / "sensitivity.json"
HEADER = "design,job,effort,period\n"
need = verify.need


def digest(data):
    return hashlib.sha256(data).hexdigest()


def filters():
    ledger, earlier, _ = selected.load()
    later = verify.read("deferred.json.z")
    summary = verify.read("smoothing-results.json")
    need(
        not set(earlier) & set(later) and len(earlier) == len(later) == 36,
        "ledger size",
    )
    need(
        digest((HERE.parent / "deferred.json.z").read_bytes())
        == summary["audit_sha256"],
        "audit",
    )
    for tag, records in (("selective", earlier), ("complete", earlier | later)):
        for key, study in ledger["tasks"].items():
            lines = []
            for m in verify.M:
                for s in verify.S:
                    label = f"{key}-{m}-{s}"
                    v = verify.inspect(records[label]) if label in records else ""
                    need(v or tag == "selective", "missing full audit")
                    lines.append(f"{m},s{s},1,{v}\n")
            yield tag, key, HEADER + "".join(lines), study["design"]


def devices():
    need(digest(SOURCE.read_bytes()) == HIST, "historical excerpt")
    source = csv.reader(io.StringIO(SOURCE.read_text(encoding="ascii")), strict=True)
    need(
        next(source) == ["dut", "vdd", "vbbn", "vbbp", "frequency", "state"], "headings"
    )
    values = defaultdict(dict)
    for d, v, n, p, f, state in source:
        key = int(v), int(n), int(p)
        name = int(d)
        need(
            state == "ok" and Q(f) > 0 and key not in values[name],
            "invalid historical reading",
        )
        values[name][key] = 1 / Q(f)
    need(set(values) == set(range(6, 11)), "device list")
    keys = sorted(values[6])
    need(
        len(keys) == 354 and all(sorted(row) == keys for row in values.values()),
        "settings",
    )
    need({k[0] for k in keys} == set(range(72, 89)), "unexpected supply labels")
    for supply in range(72, 89):
        group = [k for k in keys if k[0] == supply]
        need(len(group) in (20, 21), "nonconforming set")
        lines = [
            f"D{d},v{k[0]}_n{k[1]}_p{k[2]},1,{values[d][k]}\n"
            for d in sorted(values)
            for k in group
        ]
        yield "oscillators", str(supply), HEADER + "".join(lines), None


def pivotal(doc, limit, local, common, split):
    chosen = doc["choice"]
    if not chosen:
        return 0
    wanted = doc["keep"]
    rows = certify.schedule.parse(doc["menu"])
    own = rows[chosen]
    need(list(own) == wanted[chosen], "unfinished return")
    # Removing any chosen result leaves its cost unbounded. For each
    # rival, explicitly seek a case it can no longer rule out.
    total = len(own)
    for j, labels in wanted.items():
        if j == chosen:
            continue
        for omitted in labels:
            retained = [t for t in labels if t != omitted]
            for s, (_, v) in own.items():
                target = v * (M + local) * (M + common) * M
                highest = max(
                    [0]
                    + [
                        rows[j][t][1]
                        * (M - local)
                        * (M + limit)
                        * (M + common if t == s and not split else M - common)
                        for t in retained
                    ]
                )
                if highest < target:
                    total += 1
                    break
            else:
                raise ValueError("dispensable evidence")
    need(total == doc["candidates"][chosen]["jobs"], "certificate size")
    return total


def emit(rows, label, task, args, doc):
    """Keep full-precision alternatives, including equal-cost and excluded rows."""
    limit, local, common, split, fixed = args
    options = doc["candidates"]
    eligible = {
        name: v["effort"]
        for name, v in options.items()
        if "effort" in v and (fixed is None or fixed == name)
    }
    best = min(eligible.values(), default=None)
    tied = {k for k, v in eligible.items() if v == best}
    for name, detail in options.items():
        pair = detail.get("witness_rival_case") or ["", ""]
        rows.append(
            [
                label,
                task,
                limit,
                local,
                common,
                int(split),
                fixed or "",
                name,
                int(name == doc["choice"]),
                int(name in tied and len(tied) > 1),
                int(detail["unbounded"]),
                detail.get("limit_needed_ppm", ""),
                detail.get("excess", ""),
                detail.get("effort", ""),
                detail.get("jobs", ""),
                (detail.get("local_radius") or {}).get("fraction", ""),
                (detail.get("common_radius") or {}).get("fraction", ""),
                *pair,
            ]
        )


def alternatives(rows):
    from collections import Counter

    counts = Counter()
    table = io.StringIO()
    writer = csv.writer(table, lineterminator="\n")
    writer.writerow(
        [
            "source",
            "menu",
            "limit_ppm",
            "local_ppm",
            "common_ppm",
            "separate",
            "fixed",
            "option",
            "chosen",
            "price_tie",
            "unbounded",
            "minimum_ppm",
            "excess",
            "effort",
            "jobs",
            "local_radius",
            "common_radius",
            "witness_rival",
            "witness_case",
        ]
    )
    writer.writerows(rows)
    selected = [r for r in rows if r[0] == "oscillators" and r[9] and r[8]]
    counts.update(tuple(r[2:6]) for r in selected)
    need(counts == {(20100, 0, 0, 0): 14, (20100, 0, 10000, 0): 7}, "tied menu count")
    need(len(rows) == 16 * (12 * 4 + 17 * 5), "candidate row coverage")
    supply = {
        r[7]: (r[11], r[13])
        for r in rows
        if r[0] == "oscillators"
        and r[1] == "77"
        and r[2:6] == [20100, 0, 0, 0]
        and r[9]
    }
    need(
        supply == {"D7": (9343, 25), "D8": (0, 25), "D9": (16857, 25)},
        "supply label 77",
    )
    return table.getvalue().encode("ascii")


def item(raw, fixed, limit, local, common, split, extra=None):
    args = (limit, local, common, split, fixed)
    doc = certify.make(raw, *args)
    chosen = reader.verify(raw, doc, *args)
    if extra is not None:
        emit(*extra, args, doc)
    n = pivotal(doc, *args[:-1])
    label = (
        fixed
        or chosen
        or min(doc["candidates"], key=lambda k: Q(doc["candidates"][k]["excess"]))
    )
    val = doc["candidates"][label]
    return {
        "choice": chosen,
        "reported_candidate": label,
        "effort": val.get("effort"),
        "minimum_ppm": doc["minimum_limit_ppm"],
        "excess": val["excess"],
        "local_radius": val["local_radius"],
        "common_radius": val["common_radius"],
        "adverse_rival_case": val["witness_rival_case"],
        "pivotal_reports": n,
        "receipt_sha256": digest(json.dumps(doc, sort_keys=True).encode()),
    }


def scenarios():
    for lim in (0, 20100):
        for e, r in [(0, 0), (10000, 0), (0, 10000), (0, 50000), (5000, 50000)]:
            for s in range(1 + int(r > 0)):
                yield lim, e, r, bool(s)


def compile_report(rows):
    need(digest((HERE / "plan.md").read_bytes()) == PLAN, "plan")
    sets = list(filters()) + list(devices())
    result = []
    for lim, e, r, split in scenarios():
        summary = {}
        for kind, case, raw, fixed in sets:
            row = item(raw, fixed, lim, e, r, split, (rows, kind, case))
            sub = summary.setdefault(
                kind, {"certified": 0, "total_effort": 0, "rows": {}}
            )
            sub["rows"][case] = row
            if row["choice"]:
                sub["certified"] += 1
                sub["total_effort"] += row["effort"]
        result.append(
            {"limit": lim, "local": e, "common": r, "separate": split, "sets": summary}
        )
        print(
            lim,
            e,
            r,
            "separate" if split else "matched",
            " ".join(
                f"{k} {v['certified']} ({v['total_effort']})"
                for k, v in summary.items()
            ),
            flush=True,
        )
    return {
        "protocol": PROTOCOL,
        "plan_sha256": PLAN,
        "historical_sha256": HIST,
        "credit": "Tim Strobel, DaRUS V1, doi:10.18419/DARUS-5866, CC BY 4.0. Derived reciprocal-frequency sensitivity.",
        "computed_assumptions_only": True,
        "new_measurements": 0,
        "results": result,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("--first", action="store_true")
    args = cli.parse_args()
    rows = []
    result = compile_report(rows)
    payload = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode("ascii")
    if args.first:
        with OUTPUT.open("xb") as f:
            f.write(payload)
    need(OUTPUT.read_bytes() == payload, "results changed")
    extra = alternatives(rows)
    table = HERE / "alternatives.csv"
    if args.first:
        with table.open("xb") as file:
            file.write(extra)
    need(table.read_bytes() == extra, "candidate table changed")
    print(
        "All",
        len(rows),
        "candidate rows checked. Equal minimum price in 21 device menus.",
    )
    print(
        "Checked", len(result["results"]) * 29, "menus and scenarios.", digest(payload)
    )
