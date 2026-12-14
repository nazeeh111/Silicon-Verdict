"""Recheck each frozen path under its stable pins on the original two routed graphs."""

import argparse
import csv
import io
import json
import subprocess
from collections import Counter
from pathlib import Path

from asic.accumulator.study import pack, unpack
from asic.recurrence import archives, replay
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import delivery, panel, shared, stage, targets

KEY = "feedback-shared"
ROOT = panel.RECORDS / "conditional"
OUT = stage.OUT / "conditional"
PREFIX = "audit/deployment/conditional/"
FILES = ("rows.csv", "summary.json", "probes.json")
PIN = "83f657e5caec8fed57864c37426026745566bd982d95c5a384fe97827a30b3d1"


def requests(book, side):
    result = {}
    for tag, entry in targets.selected(book).items():
        for row in entry["paths"][side]:
            for c in CORNERS:
                uid = tag + "-" + c + "-" + str(row["lane"])
                require(uid not in result, "ambiguous request")
                result[uid] = (row, replay.command(row, c))
    require(len(result) == 324, "missing request")
    return result


def inspect(row, body):
    answer = replay.evaluate("period", row, body)
    if answer["status"] == "exact":
        check = json.loads(body)["checks"][0]
        require(
            check["source_clock"] == check["target_clock"] == "clk"
            and check["source_clock_edge"] == check["target_clock_edge"] == "rise"
            and answer["required_fs"] > 0,
            "unexpected edge",
        )
        wires = [step["net"] for step in check["source_path"]]
        if wires != [net for net, *_ in row["path"] for _ in range(2)]:
            return {"status": "different_wire", "nets": wires}
    return answer


def margins(q, ceilings, w):
    if any(v is None for p in q for v in p):
        return {"status": "unresolved", "winner": None, "clear": False}
    require(len(q) == len(ceilings) == 6 and w in (0, 1), "incomplete conditions")
    gaps = [b - a for row in q for a, b in zip(row[:2], row[2:], strict=True)]
    overhead = min(min(row) - v for row, v in zip(q, ceilings, strict=True))
    scores = [min(gaps), -max(gaps)]
    best = max(scores)
    return {
        "status": "exact",
        "winner": scores.index(best) if best > 0 else None,
        "gaps_fs": gaps,
        "overhead_fs": overhead,
        "predicted_gap_fs": scores[w],
        "margin_fs": min(overhead, scores[w]),
        "clear": min(overhead, scores[w]) > 50000,
        "any_clear": min(overhead, best) > 50000,
        "positive": min(overhead, scores[w]) > 0,
    }


def analyze(book, result):
    jobs = {k: requests(book, k) for k in panel.SIDES}
    require(
        set(result) == set(panel.SIDES)
        and all(result[k].keys() == q.keys() for k, q in jobs.items()),
        "probe inventory",
    )
    events = {}
    count = Counter()
    b = io.StringIO()
    write = csv.writer(b, lineterminator="\n")
    write.writerow(
        [
            "entry",
            "assignment",
            "corner",
            "lane",
            "status",
            "required_fs",
            "control_fs",
            "request",
            "reply",
        ]
    )
    for tag, t in targets.selected(book).items():
        values = []
        limits = []
        worst = {}
        for k in panel.SIDES:
            worst[k] = {}
            for c in CORNERS:
                original = book["controls_fs"][k][c]
                limits.append(original)
                group = []
                for lane in t["lanes"][k]:
                    uid = tag + "-" + c + "-" + str(lane)
                    row, script = jobs[k][uid]
                    text = result[k][uid]
                    r = inspect(row, text)
                    value = r.get("required_fs")
                    group.append(value)
                    count[r["status"]] += 1
                    write.writerow(
                        [
                            tag,
                            k,
                            c,
                            lane,
                            r["status"],
                            value,
                            original,
                            digest(script.encode()),
                            digest(text.encode()),
                        ]
                    )
                values.append(group)
                if None in group:
                    worst[k][c] = None
                else:
                    x, y = max(group[:2]), max(group[2:])
                    old = t["winner"]
                    worst[k][c] = {
                        "periods_fs": [x, y],
                        "difference_fs": x - y,
                        "excess_fs": (x, y)[old] - min(x, y),
                    }
        m = margins(values, limits, t["winner"])
        events[tag] = {
            "sdf_fs": t["score_fs"],
            "prediction": t["winner"],
            "worst": worst,
            "values_fs": values,
            "limits_fs": limits,
            **m,
            "joint": m["clear"] and t["score_fs"] > 50000,
        }
    require(sum(count.values()) == 648 and len(events) == 27, "experiment size")
    census = {}
    for kind in ("target", "draw"):
        rows = [
            r for k, r in events.items() if k.endswith("target") == (kind == "target")
        ]
        agreed = [r for r in rows if r["status"] == "exact" and r["winner"] is not None]
        census[kind] = {
            "n": len(rows),
            "complete": sum(r["status"] == "exact" for r in rows),
            "consistent_order": len(agreed),
            "as_predicted": sum(r["winner"] == r["prediction"] for r in agreed),
            **{
                key: sum(r.get(key, False) for r in rows)
                for key in ("positive", "clear", "any_clear", "joint")
            },
        }
    report = {
        "schema": "sv-shared-timing-1",
        "evidence": "conditional_static_timing",
        "physical": False,
        "approved": False,
        "protocol": shared.PLAN,
        "selection": shared.PIN,
        "gates": targets.PIN,
        "counts": dict(count),
        "groups": census,
        "cases": events,
    }
    print("Checks", dict(count), census, flush=True)
    return report, b.getvalue().encode()


def run(sta, fetch):
    book = targets.check()
    verify(fetch)
    replies = {}
    for side in panel.SIDES:
        graph = delivery.record(side, fetch)
        require(graph[0]["gds_sha256"] == book["gds"][side], "layout")
        jobs = requests(book, side)
        replies[side] = replay.run(sta, stage.OUT / ("queries-" + side), graph, jobs, 3)
    OUT.mkdir(exist_ok=False, parents=True)
    (OUT / "probes.json").write_bytes(formatted(pack(replies)))
    results, table = analyze(book, replies)
    (OUT / "summary.json").write_bytes(formatted(results))
    (OUT / "rows.csv").write_bytes(table)


def check(raw=False, fetch=False, admit=False):
    book = targets.check()
    p = ROOT / (KEY + ".json")
    h = digest(p.read_bytes())
    require(PIN == h or (admit and PIN is None and raw), "shared receipt")
    docs, receipt = archives.read(KEY, ["summary.json"], root=ROOT, prefix=PREFIX)
    meta = receipt["manifest"]
    require(
        set(meta["files"]) == {PREFIX + k for k in FILES}
        and digest((ROOT / "rows.csv").read_bytes())
        == meta["files"][PREFIX + "rows.csv"],
        "input hashes",
    )
    if raw or fetch:
        for k in [
            shared.OUTPUT,
            shared.FRAME,
            targets.OUTPUT,
            panel.BASE / "shared.md",
            panel.BASE / "targets.py",
        ]:
            v = subprocess.check_output(
                [
                    "git",
                    "show",
                    meta["head_sha"] + ":" + k.relative_to(panel.ROOT).as_posix(),
                ]
            )
            require(k.read_bytes() == v, "different input " + k.name)
        files = archives.raw(receipt, KEY, fetch)
        answers = unpack(json.loads(files[PREFIX + "probes.json"]))
        observed, rows = analyze(book, answers)
        require(
            formatted(observed) == files[PREFIX + "summary.json"]
            and rows == files[PREFIX + "rows.csv"],
            "replay drift",
        )
    doc = docs["summary.json"]
    require(
        doc["selection"] == shared.PIN
        and doc["gates"] == targets.PIN
        and doc["protocol"] == shared.PLAN
        and doc["physical"] is doc["approved"] is False
        and sum(doc["counts"].values()) == 648
        and len(doc["cases"]) == len(targets.selected(book)) == 27,
        "coverage",
    )
    print("CONDITIONAL", h, doc["groups"])
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sta", type=Path)
    for opt in ("raw", "fetch", "admit"):
        cli.add_argument("--" + opt, action="store_true")
    args = cli.parse_args()
    if args.sta:
        run(args.sta.resolve(), args.fetch)
    else:
        check(args.raw or args.fetch, args.fetch, args.admit)
