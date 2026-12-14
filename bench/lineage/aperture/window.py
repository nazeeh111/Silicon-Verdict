"""Publish a small, reproducible slice of each archived transient for local inspection."""

import argparse
import csv
import io
import json
from itertools import pairwise
from pathlib import Path

from asic.accumulator.study import unpack
from asic.recurrence import archives
from manufacturing.records import digest, require

from . import independent, predict, prime, records

ROOT = predict.HERE / "repaired"
WEB = Path(__file__).resolve().parents[3] / "docs" / "register"
NAME = "window.SV_REGISTER="
SPAN = 1200
PIN = "df96783ebb1a035d7da4376e6c9fee41f74f6ced4077d360f532e6a68aeccd10"
SUPPLY = {"ff": 1320, "tt": 1200, "ss": 1080}


def data(files, k, summary):
    chunks = []
    for i in range(summary["chunks"]):
        part = unpack(json.loads(files[records.BASE + f"{k}-{i:03}.json"]))
        require(isinstance(part, str) and part.endswith("\n"), "raw block")
        chunks.append(part)
    output = "".join(chunks)
    require(
        digest((json.dumps(output) + "\n").encode()) == summary["uncompressed_sha256"],
        "record drift",
    )
    return output


def windows(raw, summary, case):
    info = summary["observations"]
    require(not info["wrong"], "requires qualified observed values")
    cols = summary["model"]["columns"]
    signals = info["signals"]
    times = [s["clock_ps"][1] for s in signals]
    wires = [
        [cols.index(s["wire"] + "/" + pin) + 1 for pin in ("CLK", "D", "Q")]
        for s in signals
    ]
    by_lane = [[] for _ in signals]
    a, b = min(times) - SPAN, max(times) + SPAN
    for line in raw.splitlines():
        t = float(line.split(None, 1)[0]) * 1e12
        if t < a or t > b:
            continue
        values = line.split()
        require(len(values) == len(cols) + 1, "missing probe")
        for tt, idx, trace in zip(times, wires, by_lane, strict=True):
            if abs(t - tt) <= SPAN:
                trace.append(
                    [
                        round((t - tt) * 1000),
                        *(round(float(values[i]) * 10000) for i in idx),
                    ]
                )
    result = []
    for lane, entry, pts in zip(case["lanes"], signals, by_lane, strict=True):
        require(
            entry["wire"] == f"lane_{lane}.sampled[7]" and len(pts) > 260,
            "window inventory",
        )
        target = round(entry["D_minus_capture_ps"] * 1000)
        result.append(
            {
                "lane": lane,
                "bit": entry["Q"],
                "capture_fs": round(entry["clock_ps"][1] * 1000),
                "D_fs": target,
                "points": pts,
            }
        )
    return result


def validate(panel, case, c, s, observation):
    lanes = panel["lanes"]
    limit = (4 if s == "fine" else 8) * 1000 + 2
    require(
        [r["lane"] for r in lanes] == case["lanes"]
        and [r["bit"] for r in lanes] == observation["bits"],
        "selection",
    )
    for i, lane in enumerate(lanes):
        pts = lane["points"]
        times = [p[0] for p in pts]
        require(
            all(len(p) == 4 and all(type(v) is int for v in p) for p in pts)
            and times[0] <= -SPAN * 1000 + limit
            and times[-1] >= SPAN * 1000 - limit
            and max(map(abs, times)) <= SPAN * 1000
            and all(0 <= y - x <= limit for x, y in pairwise(times)),
            "truncated window",
        )
        mid = SUPPLY[c] * 5
        rises = independent.crossings(times, [z[1] for z in pts], mid, 0)
        require(any(sign and abs(t) < 20 for sign, t in rises), "wrong clock alignment")
        d = lane["D_fs"]
        require(
            d == round(observation["arrival_relative_ps"][i] * 1000),
            "lost crossing time",
        )
        edges = independent.crossings(times, [z[2] for z in pts], mid, 0)
        if abs(d) < SPAN * 1000 - limit:
            require(
                len(edges) == 1
                and edges[0][0] == bool(case["new"])
                and abs(edges[0][1] - d) < 100,
                "wrong D arrival",
            )
        require((pts[-1][3] > mid) == bool(lane["bit"]), "final classification")


def build(fetch=False):
    plan = prime.program()
    locks = records.registered(prime.STAGE, (ROOT / "index.json").read_bytes())
    results = records.read(locks, plan, stage=prime.STAGE)
    score = records.evaluate(results, plan, True)
    require(
        score["eligible"] == 6 and score["complete"],
        "requires complete qualified results",
    )
    tables = {}
    for key, rec in results.items():
        c, s = key.split("/")
        names = [k + ".json" for k in plan["trials"]]
        meta, receipt = archives.read(
            prime.STAGE, names, prefix=records.BASE, root=ROOT / key
        )
        files = archives.raw(receipt, prime.STAGE, fetch)
        for arm, case in plan["trials"].items():
            summary = meta[arm + ".json"]
            raw = data(files, arm, summary)
            item = {
                "source": receipt["pin"]["commit"],
                "run": receipt["pin"]["run"],
                "arm": arm,
                "corner": c,
                "condition": s,
                "period_ps": summary["model"]["period_ps"],
                "supply_mv": SUPPLY[c],
                "new": case["new"],
                "old": case["old"],
                "inputs": case["stimulus"],
                "predictions": case["corner"][c]["bits"],
                "lanes": windows(raw, summary, case),
            }
            validate(item, case, c, s, rec[arm])
            tables[arm + "/" + key] = item
        print("Extracted", key, flush=True)
    require(len(tables) == 30, "missing profiles")
    return {
        "scope": "reduced_circuit_simulation",
        "physical": False,
        "records": tables,
        "scores": score["scores"],
        "inputs_sha256": prime.IDENTITY,
        "evidence": records.INDEX[prime.STAGE],
    }


def encode(doc):
    return (
        NAME
        + json.dumps(doc, allow_nan=False, separators=(",", ":"), sort_keys=True)
        + ";\n"
    ).encode()


def table(doc):
    output = io.StringIO()
    csvout = csv.writer(output, lineterminator="\n")
    csvout.writerow(
        [
            "alternative",
            "corner",
            "test",
            "lane",
            "period_ps",
            "capture_fs",
            "D_minus_capture_fs",
            "Q",
            "old",
            "new",
            "run",
            "archive",
        ]
    )
    for key, item in sorted(doc["records"].items()):
        for q in item["lanes"]:
            csvout.writerow(
                [
                    *key.split("/"),
                    q["lane"],
                    item["period_ps"],
                    q["capture_fs"],
                    q["D_fs"],
                    q["bit"],
                    item["old"],
                    item["new"],
                    item["run"],
                    item["source"],
                ]
            )
    return output.getvalue().encode()


def replay():
    body = (WEB / "samples.js").read_bytes()
    require(
        digest(body) == PIN
        and body.startswith(NAME.encode())
        and body.endswith(b";\n"),
        "unregistered data",
    )
    doc = json.loads(body[len(NAME) : -2])
    require(
        encode(doc) == body
        and doc["physical"] is False
        and doc["scope"] == records.PROTOCOL
        and doc["inputs_sha256"] == prime.IDENTITY
        and doc["evidence"] == records.INDEX[prime.STAGE],
        "scope",
    )
    plan = prime.program()
    locks = records.registered(prime.STAGE, (ROOT / "index.json").read_bytes())
    outcomes = records.read(locks, plan, stage=prime.STAGE)
    require(
        records.evaluate(outcomes, plan, True)["scores"] == doc["scores"],
        "incorrect scoreboard",
    )
    for arm, case in plan["trials"].items():
        for key, values in outcomes.items():
            c, s = key.split("/")
            item = doc["records"][arm + "/" + key]
            validate(item, case, c, s, values[arm])
            pin = json.loads((ROOT / key / (prime.STAGE + ".json")).read_bytes())["pin"]
            require(
                item["predictions"] == case["corner"][c]["bits"]
                and item["source"] == pin["commit"]
                and item["run"] == pin["run"]
                and item["period_ps"] == prime.inputs()[f"{arm}/{key}"]["period_ps"],
                "source",
            )
    require(
        len(doc["records"]) == 30
        and table(doc) == (WEB / "crossings.csv").read_bytes(),
        "different CSV",
    )
    print(len(body), "bytes. 30 voltage records, 120 lanes.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("raw", "fetch", "write"):
        cli.add_argument("--" + key, action="store_true")
    args = cli.parse_args()
    if args.write or args.raw or args.fetch:
        doc = build(args.fetch)
        payload = encode(doc)
        print(digest(payload))
        if args.write:
            WEB.mkdir(exist_ok=True)
            for k, v in (("samples.js", payload), ("crossings.csv", table(doc))):
                with (WEB / k).open("xb") as out:
                    out.write(v)
        require((WEB / "samples.js").read_bytes() == payload, "raw trace check")
    if not args.write:
        replay()
