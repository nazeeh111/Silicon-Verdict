"""Exercise exactly the frozen four-lane transitions and replay each conditional path."""

import argparse
import json
from collections import Counter
from pathlib import Path

from asic.accumulator.study import pack, unpack
from asic.accumulator.timing import assumptions
from asic.recurrence import archives, replay
from benchmark.product.sources import dump, need, put, sha
from characterization.paired.replay import evaluate
from manufacturing.comparison import CORNERS

from . import chains, coverage, delivery, device, pairs, pincheck, sampler, trials

OUTPUT = device.BUILD / "conditional"
PREFIX = "audit/masked/conditional/"
KEY = "feedback-vectors"
FILES = ("evaluation.json", "probes.json", "clock.json")
PINS = {
    "mask": "89df36972aa9cd929847774f64b2d9f6a7b677b8b097bf8ba13155cdd2143947",
}


def entries(data):
    collected = {}
    controls = data["controls_fs"]
    need(
        set(controls) == set(CORNERS) and data["physical"] is data["approved"] is False,
        "control inventory",
    )
    for pair in chains.COMPARISONS:
        key = sampler.name(pair)
        item = data["comparisons"][key]
        exposure = item["totals"]["eligible"]
        samples = item["references"]
        need(
            len(samples) == min(exposure, 8) == len({r["rank"] for r in samples})
            and bool(item["target"]) == bool(exposure),
            "reference coverage",
        )
        spots = [("reference" + str(i), r) for i, r in enumerate(samples)]
        if exposure:
            spots.append(("target", item["target"]))
        for name, r in spots:
            tag = key + "/" + name
            words = [j for i in pair for j in chains.banks(i)]
            need(
                words == r["assignment"] == [w["lane"] for w in r["rows"]]
                and r["score"] == sampler.bounds(r["envelopes_fs"], controls),
                "assignment or decision changed",
            )
            u, v = r["u"], r["v"]
            need(
                all(r[k] == t for k, t in pairs.answer(u, v).items())
                and u ^ v == 1 << r["launch"]
                and 0 <= r["launch"] < 16
                and 0 <= r["bit"] < 16
                and ((r["q2"] ^ v) >> r["bit"]) & 1
                and tag not in collected,
                "mask, edges or duplicate",
            )
            for j, row in enumerate(r["rows"]):
                need(
                    row["launch"] == r["launch"]
                    and row["bit"] == r["bit"] == row["output"]
                    and row["path"][0][1] == (u >> r["launch"]) & 1
                    and row["path"][-1][1] == (v >> r["bit"]) & 1
                    and row["launch_q"] == row["path"][0][2]
                    and row["capture_d"] == row["path"][-1][3]
                    and set(row["case"]) == set(row["side"]),
                    "different signed row",
                )
                for c in CORNERS:
                    need(
                        [x * 1000 for x in row["timing"][c]["period_ps"]]
                        == r["envelopes_fs"][c][j],
                        "different interval",
                    )
            collected[tag] = r
    need(len(data["comparisons"]) == 3, "pair census")
    return collected


def command(path, corner):
    need(corner in CORNERS, "stage")
    body = [
        "read_liberty ../" + corner + ".lib",
        "read_verilog ../chip.v",
        "link_design " + device.TOP,
        "read_sdc ../chip.sdc",
        "read_spef ../chip.spef",
        *assumptions(),
        "set_case_analysis 1 [get_ports {ui_in*}]",
    ]
    for p, x in sorted(path["case"].items()):
        pincheck.pin(p)
        need(type(x) is int and x in (0, 1), "side value")
        body.extend(
            [
                "set p [get_pins {" + p + "}]",
                'if {[llength $p] != 1} { error "ambiguous case pin" }',
                f"set_case_analysis {x} $p",
            ]
        )
    for w, e, q, d in path["path"]:
        pincheck.pin(q)
        pincheck.pin(d)
        need(type(e) is int and e in (0, 1), "edge")
    q = path["launch_q"]
    d = path["capture_d"]
    need(q.endswith("/Q") and d.endswith("/D"), "clock endpoints")
    mode = "-fall_through" if path["path"][0][1] else "-rise_through"
    end = "-fall_to" if path["path"][-1][1] else "-rise_to"
    body.extend(
        [
            "report_checks -path_delay max -from [all_registers -clock_pins] "
            + mode
            + " [get_pins {"
            + q
            + "}] "
            + end
            + " [get_pins {"
            + d
            + "}]"
            + " -digits 8 -group_path_count 1 -endpoint_path_count 1 -format json > result.json",
            'puts "END_PROBE"',
        ]
    )
    return "\n".join(body) + "\n"


def requests(stimuli):
    jobs = {}
    for name, entry in stimuli.items():
        for i, row in enumerate(entry["rows"]):
            for c in CORNERS:
                uid = sha(dump([name, i, c]))
                need(uid not in jobs, "duplicate request")
                jobs[uid] = (row, command(row, c))
    return jobs


def analyze(selected, raw):
    cases = entries(selected)
    jobs = requests(cases)
    need(set(jobs) == set(raw), "incomplete replay")
    conditions = selected["controls_fs"]
    tally = Counter()
    rows = {}
    for name, r in cases.items():
        result = {}
        levels = {}
        for c in CORNERS:
            hits = []
            for i, item in enumerate(r["rows"]):
                uid = sha(dump([name, i, c]))
                obs = evaluate("period", item, raw[uid])
                obs["query"] = sha(jobs[uid][1].encode())
                obs["result"] = sha(raw[uid].encode())
                tally[obs["status"]] += 1
                hits.append(obs)
            result[c] = hits
            if all(v["status"] == "exact" for v in hits):
                levels[c] = [[v["required_fs"]] * 2 for v in hits]
        decision = None
        if len(levels) == 3:
            observed = sampler.bounds(levels, conditions)
            winner = r["score"]["winner"]
            gap = min(observed["gaps_fs"][winner])
            clearance = observed["clearance_fs"]
            decision = {
                "values_fs": levels,
                "prespecified_winner": winner,
                "signed_gap_fs": gap,
                "minimum_clearance_fs": clearance,
                "positive": min(gap, clearance) > 0,
                "strict_25ps": min(gap, clearance) > 50000,
                "observed": observed,
                "gap_each_corner_fs": observed["gaps_fs"][winner],
            }
        rows[name] = {"test": sha(dump(r)), "status": result, "decision": decision}
    summaries = {}
    for category in ("target", "reference"):
        values = [
            v["decision"]
            for k, v in rows.items()
            if k.split("/")[-1].startswith(category)
        ]
        summaries[category] = {
            "count": len(values),
            "missing": values.count(None),
            "positive": sum(v["positive"] for v in values if v),
            "strict_25ps": sum(v["strict_25ps"] for v in values if v),
        }
    return {
        "protocol": trials.forecast.ACTIVATION,
        "references": sha(dump(selected)),
        "physical": False,
        "approved": False,
        "tally": dict(tally),
        "groups": summaries,
        "rows": rows,
    }


def compute(mode, sta, fetch):
    study, selected, _ = trials.read(mode)
    ref = delivery.record(mode, fetch)
    need(study["release"] == ref[0], "layout binding")
    vectors = entries(selected)
    queries = requests(vectors)
    if queries:
        probes = pincheck.run(
            ref[1], list(vectors.values()), device.BUILD / "verify-vectors"
        )
        data = replay.run(sta, device.BUILD / "requested", ref, queries, 2)
    else:
        probes = None
        data = {}
    report = analyze(selected, data)
    for name, value in zip(FILES, (report, probes, pack(data)), strict=True):
        put(OUTPUT / name, dump(value))
    print(report["tally"], report["groups"], flush=True)


def read(mode, raw=False, fetch=False, admit=False):
    study, selected, _ = trials.read(mode)
    root = coverage.OUTPUT / mode
    blob = (root / (KEY + ".json")).read_bytes()
    need(
        sha(blob) == PINS.get(mode) or (mode not in PINS and admit and raw),
        "unbound conditional timing",
    )
    receipt = json.loads(blob)
    names = archives.check(receipt, KEY)["files"]
    need(set(names) == {PREFIX + k for k in FILES}, "unexpected conditional artifact")
    records = {}
    for k in FILES[:2]:
        value = (root / k).read_bytes()
        need(names[PREFIX + k] == sha(value), "modified timing evaluation")
        records[k] = json.loads(value)
    result = records[FILES[0]]
    cases = entries(selected)
    need(
        result["physical"] is result["approved"] is False
        and result["references"] == sha(dump(selected))
        and set(result["rows"]) == set(cases)
        and all(r["test"] == sha(dump(cases[k])) for k, r in result["rows"].items()),
        "different replay inputs",
    )
    if raw:
        files = archives.raw(receipt, KEY, fetch)
        traces = unpack(json.loads(files[PREFIX + FILES[-1]]))
        ref = delivery.record(mode, fetch)
        need(
            study["release"] == ref[0] and analyze(selected, traces) == result,
            "replay drift",
        )
        if cases:
            pincheck.check(ref[1], list(cases.values()), records[FILES[1]])
        else:
            need(records[FILES[1]] is None, "unclaimed probe records")
    print("CONDITIONED", mode, sha(blob), result["tally"], result["groups"])
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=trials.forecast.stage.TARGETS)
    p.add_argument("--sta", type=Path)
    for k in ("raw", "fetch", "admit"):
        p.add_argument("--" + k, action="store_true")
    opt = p.parse_args()
    if opt.sta:
        compute(opt.mode, opt.sta.resolve(), opt.fetch)
    else:
        read(opt.mode, opt.raw or opt.fetch, opt.fetch, opt.admit)
