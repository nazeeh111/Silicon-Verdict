"""Rebuild all 19,200 held endpoint comparisons with exact decimal intervals."""

import argparse
import json
import re
from collections import Counter
from decimal import Decimal
from itertools import product

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from .... import endpoints
from .. import audit as original
from .. import compare, precision, run, study
from .. import probe as base
from . import probe as p

PREFIX = original.PREFIX + "order/"
ROOT = p.HERE / "records"
RECORD = (
    "49492447900",
    "232d528dbfd6291eb19f0cc255865646524286c5",
    "161286c5e0bf4f0c4a099d26b25ce68e1485a831",
    "a1a8f62937918e19228712a14e10036d6462dc5399b1d0d0fad727751cb780fc",
)
OUTPUT = ROOT / "summary.json"
HASH = "bb8f9a0de5692d4f2a031aa1719b02570da8e49011eadf708315ea4a57fba82c"
NAMES = [k + "/record.json" for k in p.VERSIONS]
LABELS = {"-".join(t) for t in product(p.NETWORKS, p.p.VIEWS, p.ORDERS)}
UNIT = Decimal(10) ** 12
FORMAT = re.compile(r"(?m)^\s*(-?[0-9]+\.[0-9]{9})\s+slack \((MET|VIOLATED)\)\s*$")
HEADER = re.compile(
    r"Startpoint: (\S+) \(rising edge-triggered flip-flop clocked by clk\)\n"
    r"Endpoint: (\S+) \(rising edge-triggered flip-flop clocked by clk\)\n"
    r"Path Group: clk\nPath Type: (min|max)\n"
)


def locked(meta, data):
    m = archives.check(meta, p.STAGE)
    run_id, ref, head, seal = RECORD
    wanted = {
        PREFIX + k + "/" + v + ".json" for k in p.VERSIONS for v in LABELS | {"record"}
    }
    require(
        digest(formatted(m)) == seal
        and m["head_sha"] == head
        and meta["pin"] == {"run": run_id, "commit": ref, "manifest_sha256": seal}
        and m["files"].keys() == wanted,
        "mismatched history archive",
    )
    for label in p.VERSIONS:
        item = data[label + "/record.json"]
        calls = item["programs"]
        require(
            {k: v for k, v in item.items() if k != "programs"}
            == {**p.identity(), "version": label}
            and set(calls) == LABELS
            and all(
                call["clock_count"] == "REGISTER_CENSUS 400"
                and call["finished"] is True
                and call["version"] == label
                and call["warnings"] == []
                for call in calls.values()
            ),
            "script version, order or STA diagnostics",
        )


def detailed(raw, mode, regs):
    blocks = re.split(r"(?m)(?=^Startpoint: )", raw.decode())
    require(len(blocks) == 401 and not blocks[0].strip(), "incomplete text endpoints")
    rows = {}
    for block in blocks[1:]:
        m = HEADER.match(block)
        require(m and m[3] == mode, "text header")
        source, end = m[1], m[2]
        tail = FORMAT.findall(block)
        require(
            source in regs
            and end in regs
            and end not in rows
            and len(tail) == 1
            and block.rstrip().endswith("slack (" + tail[0][1] + ")")
            and block.count("data arrival time") == 2
            and block.count("data required time") == 2
            and " " + source + "/CLK " in block
            and " " + end + "/CLK " in block
            and " " + source + "/Q " in block
            and " " + end + "/D " in block
            and ("library " + ("hold" if mode == "min" else "setup") + " time")
            in block,
            "inconsistent text path " + end,
        )
        value = Decimal(tail[0][0]) * 1000
        require((value >= 0) == (tail[0][1] == "MET"), "wrong displayed sign")
        rows[end] = (value, source)
    require(rows.keys() == regs.keys(), "incomplete table")
    return rows


def anchor(version, name, c, report):
    if version == "instrumented":
        entry = study.ROOT / "decisions.json"
        body = entry.read_bytes()
        require(digest(body) == study.SHA, "historical register result")
        return json.loads(body)["registers"][name]["controls"][c]["paths"][report][
            "sha256"
        ]
    key = ("archive" if name == "nominal" else "bare") + "/" + c
    body = (original.BASE / "initial/summary.json").read_bytes()
    require(digest(body) == original.SSCRIPT, "historical image result")
    return json.loads(body)["reports"][key]["endpoints"][report]["path_sha256"]


def extract(files, regs):
    indexed = {}
    category = Counter()
    for name, c in product(p.NETWORKS, p.p.VIEWS):
        for ver, order in product(p.VERSIONS, p.ORDERS):
            key = ver + "/" + name + "-" + c + "-" + order
            pair = run.unpack(json.loads(files[PREFIX + key + ".json"]))
            require(
                set(pair)
                == {"held_min.json", "held_max.json", "text_min.rpt", "text_max.rpt"},
                "different recording set",
            )
            for kind in p.MODES:
                file = "held_" + kind + ".json"
                require(
                    order != "later"
                    or digest(pair[file]) == anchor(ver, name, c, file),
                    "later report differs from previous result",
                )
                pins = compare.read_paths(pair[file], regs, kind)
                text = detailed(pair["text_" + kind + ".rpt"], kind, regs)
                info = json.loads(pair[file], parse_float=Decimal)["checks"]
                for q in info:
                    slack = q["slack"]
                    eid = q["endpoint"].removesuffix("/D")
                    point = (name, c, kind, eid)
                    seq = pins[eid][1]
                    expanded, start = text[eid]
                    require(start + "/Q" == q["startpoint"], "different startpoint")
                    a, b = precision.cell(slack, 4 if ver == "image" else 9)
                    category["outside_json"] += not (a * UNIT <= expanded <= b * UNIT)
                    category["beyond_tolerance"] += not (
                        a * UNIT - Decimal(".01")
                        <= expanded
                        <= b * UNIT + Decimal(".01")
                    )
                    category["display_sign_changes"] += (expanded > 0) != (slack > 0)
                    row = indexed.setdefault(point, {})
                    require((ver, order) not in row, "duplicate observation")
                    row[ver, order] = (slack, expanded, seq)
            print(key, "verified", flush=True)
    require(
        len(indexed) == 4800 and all(len(v) == 4 for v in indexed.values()),
        "incomplete factorial",
    )
    return indexed, dict(category)


def comparison(table, left, right):
    diffs = []
    for (name, c, k, end), entries in table.items():
        a, x, pins = entries[left]
        b, y, other = entries[right]
        diffs.append(
            (y - x, k, name, c, end, pins != other, (a > 0) != (b > 0), a != b, x, y)
        )
    high = max(abs(x[0]) for x in diffs)
    return {
        "n": len(diffs),
        "changed_data_pins": sum(v[5] for v in diffs),
        "different_sign_json": sum(v[6] for v in diffs),
        "different_json": sum(v[7] for v in diffs),
        "different_text": sum(bool(v[0]) for v in diffs),
        "different_sign_text": sum((v[8] > 0) != (v[9] > 0) for v in diffs),
        "above_1ps": sum(abs(v[0]) > 1 for v in diffs),
        "max_abs_ps": str(high),
        "first_worst": min(
            [list(v[1:5]) for v in diffs if high and abs(v[0]) == high], default=None
        ),
        "hold_changes": {
            str(r): sum((v[8] > r) != (v[9] > r) for v in diffs if v[1] == "min")
            for r in (25, 50)
        },
    }


def calculate(rows, diagnostics):
    mismatch = {}
    for t in p.ORDERS:
        mismatch[t] = sorted(
            [c, "held_" + mode + ".json", endpoint + "/D", n]
            for (n, c, mode, endpoint), items in rows.items()
            if not precision.rounding(
                items["image", t][0], items["instrumented", t][0]
            )[0]
        )
    prior = json.loads((study.ROOT / "rounding.json").read_bytes())
    require(
        len(mismatch["later"]) == 128
        and mismatch["later"] == sorted(q["id"] for q in prior["mismatches"]),
        "original rounding differences not reproduced",
    )
    a, b = [{tuple(q) for q in mismatch[s]} for s in p.ORDERS]
    counts = {
        "both": len(a & b),
        "later_only": len(a - b),
        "early_only": len(b - a),
        "neither": len(rows) - len(a | b),
    }
    directions = {v: comparison(rows, (v, "later"), (v, "early")) for v in p.VERSIONS}
    builds = {o: comparison(rows, ("image", o), ("instrumented", o)) for o in p.ORDERS}
    hold = {
        f"{n}/{c}/{v}/{o}": str(
            min(
                t[v, o][1]
                for (k, h, m, _), t in rows.items()
                if n == k and c == h and m == "min"
            )
        )
        for n, c, v, o in product(p.NETWORKS, p.p.VIEWS, p.VERSIONS, p.ORDERS)
    }
    return {
        "physical": False,
        "decision": "HOLD",
        "approved": False,
        "plan": p.PLAN,
        "incompatible": counts,
        "mismatch_ids": mismatch,
        "within": directions,
        "between": builds,
        "checked_cells": 4 * len(rows),
        "text_vs_json": diagnostics,
        "minimum_hold_ps": hold,
    }


def replay(raw=False, fetch=False, write=False):
    options = {"root": ROOT, "prefix": PREFIX}
    if write:
        require((raw or fetch) and not OUTPUT.exists(), "append-only raw replay")
        meta, files = archives.seal(*RECORD[:2], p.STAGE)
        data = {t: json.loads(files[PREFIX + t]) for t in NAMES}
        locked(meta, data)
    else:
        data, meta = archives.read(p.STAGE, NAMES, **options)
        locked(meta, data)
        body = OUTPUT.read_bytes()
        require(digest(body) == HASH, "different order sensitivity report")
        summary = json.loads(body)
        if raw or fetch:
            files = archives.raw(meta, p.STAGE, fetch)
    if raw or fetch:
        fixed, nets = base.payload(fetch)
        require(
            digest(formatted(base.provenance(fixed, nets))) == base.PIN,
            "different input models",
        )
        regs, _ = endpoints.state(fixed["chip.v"], 400)
        actual = calculate(*extract(files, regs))
        if write:
            for v in p.VERSIONS:
                (ROOT / v).mkdir(parents=True, exist_ok=True)
            archives.retain(meta, p.STAGE, files, NAMES, **options)
            with OUTPUT.open("xb") as out:
                out.write(formatted(actual))
            summary = actual
        else:
            require(formatted(actual) == body, "order sensitivity changed")
    print(digest(formatted(summary)), summary["incompatible"], summary["text_vs_json"])
    print(summary["within"])
    print(summary["between"])
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for k in ("raw", "fetch", "write"):
        cli.add_argument("--" + k, action="store_true")
    replay(**vars(cli.parse_args()))
