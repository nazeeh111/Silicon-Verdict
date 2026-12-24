"""Freeze two cohorts of technology predictions. No routed values are inputs."""

import argparse
import hashlib
import json
from fractions import Fraction
from itertools import combinations, product

from asic.recurrence import archives
from benchmark.product import io

from . import engine, lock, population, reports, rtl
from .program import CONTROLS, HERE, MODES, canonical, need, sha

STAGE = "sparse-map"
PREFIX = "audit/sparse/records/"
PREDICTION = HERE / "records" / "predictions.json"
RUN = "51629742031"
COMMIT = "a372512892c9a57bf207a0bb5597453f62caea5e"
PRODUCER = "e0a794bcbf5d9fd67284e4066d395a23f0c55cdb"
MANIFEST = "540edffb3cbf5cdc21246bb990f248670c906c009ebb2a316f977629a3fee980"
PIN = "689126cab7be216f77a463c195e31d82d63c8f04c32038fbb4613d4e36be2189"


def stage_metrics(row):
    delay = row["ideal"]
    need(
        len(delay["setup"]) == len(delay["hold"]) == 10
        and delay["period_fs"] == 20000000 - min(m[0] for m in delay["setup"]) > 0
        and delay["hold_fs"] == min(m[0] for m in delay["hold"])
        and delay["missing_checks"] is False
        and row["proof"] is True,
        "incomplete ideal timing",
    )
    logic = row["logic"]
    need(
        sum(logic["counts"].values()) == 65536
        and max(map(int, logic["counts"]))
        == logic["ticks"]
        == max(logic["last_by_bit"])
        > 0,
        "stimuli",
    )
    return {"ticks": logic["ticks"], "period_fs": delay["period_fs"]}


def ballots(rows):
    def winner(keys, level):
        candidates = {k: rows[k][level] for k in keys if k in rows}
        best = min(candidates.values())
        ties = sorted(
            [k for k in candidates if candidates[k] == best],
            key=lambda name: (name not in CONTROLS, name),
        )
        return {"chosen": ties[0], "ties": ties, "score": best}

    out = {k: winner((*CONTROLS, k), "period_fs") for k in MODES}
    return {
        **out,
        "base": winner(CONTROLS, "period_fs"),
        "ideal": winner(rows, "period_fs"),
        "unit": winner(rows, "ticks"),
    }


def panels(p, m, rows):
    """Three hash-ordered controls, then largest strict opposing ratios outside them."""

    def lottery(pair):
        return hashlib.sha256(f"{p}|{m}|{pair[0]}|{pair[1]}".encode("ascii")).digest()

    ordered = sorted(combinations(sorted(rows), 2), key=lottery)
    reference = ordered[:3]
    candidates = []
    for pair in ordered[3:]:
        a, b = [rows[k] for k in pair]
        t = Fraction(a["ticks"], b["ticks"])
        s = Fraction(a["period_fs"], b["period_fs"])
        if (t - 1) * (s - 1) < 0:
            candidates.append((max(t / s, s / t), pair))
    ranked = sorted(candidates, key=lambda row: (-row[0], lottery(row[1])))
    return {
        "reference": list(map(list, reference)),
        "stress": [list(pair) for _, pair in ranked[:3]],
        "eligible": len(ranked),
        "pairs": len(ordered),
    }


def classify(screen, run):
    labels = population.candidates(run)
    table = {}
    for p, m in product(range(4), range(8)):
        by_name = {name: labels[lock.label(p, m, name)] for name in lock.METHODS}
        included = {name: rec["job"] for name, rec in by_name.items() if rec}
        rows = {k: stage_metrics(screen[label]) for k, label in included.items()}
        table[f"p{p}m{m}"] = {
            "available": included,
            "ballots": ballots(rows),
            "samples": panels(p, m, rows),
        }
    return table


def metadata(receipt, phase, tools):
    stage = STAGE if phase == "map" else "process-sparse-" + phase
    m = archives.check(receipt, stage)
    expect = {PREFIX + "tools.json"} | {
        PREFIX + name + ".json" for name in engine.jobs(phase)
    }
    need(
        set(m["files"]) == expect
        and m["files"][PREFIX + "tools.json"]
        == hashlib.sha256(canonical(tools)).hexdigest(),
        "report set or tools",
    )
    need(
        tools["phase"] == phase
        and tools["frame"] == sha(lock.FRAME)
        and tools["supplement"] == sha(population.REPLAY)
        and tools["sdc"] == sha(HERE / "design.sdc")
        and tools["tcl"] == sha(HERE / "route.tcl")
        and tools["timing"] == sha(engine.asic.BASE / "read.tcl")
        and tools["image"] == engine.IMAGE
        and tools["rcx"] == engine.asic.flow.RCX,
        "changed technology",
    )
    return m


def decode(receipt, files, phase):
    tools = json.loads(files[PREFIX + "tools.json"])
    metadata(receipt, phase, tools)
    screen = {}
    for name, (p, m, text) in engine.jobs(phase).items():
        meta, data = io.decode(phase, name, files[PREFIX + name + ".json"])
        need(meta["input"] == lock.digest(text), "variant mismatch")
        if meta["error"]:
            raise ValueError(
                "unresolved tool failure " + name + " " + str(meta["error"])
            )
        screen[name] = reports.check(phase, name, data)
    return tools, screen


def make(receipt, tools, screen):
    meta = metadata(receipt, "map", tools)
    need(
        meta["head_sha"] == PRODUCER
        and receipt["pin"]
        == {"run": RUN, "commit": COMMIT, "manifest_sha256": MANIFEST},
        "screen origin",
    )
    jobs = population.jobs()
    need(set(screen) == set(jobs), "incomplete labels")
    for label, (p, m, text) in jobs.items():
        r = screen[label]
        need(
            r["p"] == p
            and r["mask"] == m
            and r["source"] == lock.digest(text)
            and r["logic"]["frame"] == lock.check()["inputs"][str(p)]["frame"]
            and all(int(a[1][5:]) < rtl.width(p) for a in r["ideal"]["setup"]),
            "different source, task or frame",
        )
    return {
        "schema": "sv-sparse-prediction-1",
        "physical": False,
        "approved": False,
        "receipt": receipt,
        "tools": tools,
        "screen": screen,
        "cohorts": {run: classify(screen, run) for run in ("first", "replay")},
    }


def read(raw=False, fetch=False):
    need(not fetch or raw, "use --fetch with --raw")
    prediction = json.loads(PREDICTION.read_bytes())
    receipt = prediction["receipt"]
    need(receipt["pin"]["commit"] == COMMIT, "unexpected evidence")
    if raw:
        tools, screen = decode(receipt, archives.raw(receipt, STAGE, fetch), "map")
    else:
        tools, screen = prediction["tools"], prediction["screen"]
    need(
        PREDICTION.read_bytes() == canonical(make(receipt, tools, screen)),
        "prediction mismatch",
    )
    need(PIN is not None and sha(PREDICTION) == PIN, "unsealed predictions")
    return prediction


def display(data):
    for run, table in data["cohorts"].items():
        rows = [r["samples"] for r in table.values()]
        print(
            run,
            "pairs",
            sum(r["pairs"] for r in rows),
            "reference",
            sum(len(r["reference"]) for r in rows),
            "stress",
            sum(len(r["stress"]) for r in rows),
        )
        for k in MODES:
            print(
                k,
                sum(v["ballots"][k]["chosen"] == k for v in table.values()),
                "of 32 selected",
            )
    print(
        "distinct mapped files",
        len({r["map"] for r in data["screen"].values()}),
        "of",
        len(data["screen"]),
    )
    print(sha(PREDICTION))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--issue", action="store_true", help=argparse.SUPPRESS)
    args = cli.parse_args()
    if args.issue:
        need(PIN is None and not PREDICTION.exists(), "previous prediction")
        receipt, files = archives.seal(RUN, COMMIT, STAGE)
        result = make(receipt, *decode(receipt, files, "map"))
        with PREDICTION.open("xb") as f:
            f.write(canonical(result))
        display(result)
    else:
        display(read(args.raw, args.fetch))
