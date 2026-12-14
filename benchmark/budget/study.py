"""Bind each tool run, inspect every job and evaluate without conflating old and new tasks."""

import argparse
import json

import acquisition as act
import assess
import budget_metrics as score
import control
import evidence
import judgment
from control import g
from generate import encoded, hashfile, issue, r, require, sha

from asic.recurrence import archives

REGISTRY = g.TARGET / "receipts.json"
OUTCOME = g.TARGET / "holdout.json"
PHASES = act.original.STAGES


def label(side, stage):
    require(side in g.SLABS and stage in PHASES, "unrecognized run")
    return "budget-" + side + "-" + stage


def prefix(side):
    return "audit/budget/" + side + "/records/"


def batch_files(side, phase, p, raw, fetch, admit):
    base = act.directory(side)
    key = label(side, phase)
    path = base / (key + ".json")
    manifest = json.loads(path.read_bytes())
    pin = json.loads(REGISTRY.read_bytes()) if REGISTRY.exists() else {}
    if key not in pin:
        require(admit and raw, "unbound build")
        print("RECEIPT", key, hashfile(path), flush=True)
    else:
        require(pin[key] == hashfile(path), "receipt drift")
    entry = archives.check(manifest, key)
    required, inventory = evidence.names(phase, p.JOBS)
    head = prefix(side)
    translated = {head + n.removeprefix(evidence.PREFIX) for n in inventory}
    require(
        set(entry["files"]) == translated
        and len(translated) == entry["artifacts"][0]["selected"],
        "archive coverage",
    )
    for name in required:
        require(
            hashfile(base / name) == entry["files"][head + name],
            "retained table differs",
        )
    blobs = None
    if raw:
        paths = [control.ISSUED, *control.paths()]
        if phase != "prepare":
            paths.extend(
                [
                    base / name
                    for name in (
                        "before-layout.json",
                        "partners.json",
                        "prepare.json",
                        "fpga.json",
                        "network.json",
                        "fpga.csv",
                        label(side, "prepare") + ".json",
                    )
                ]
            )
        evidence.version(entry["head_sha"], paths)
        source = archives.raw(manifest, key, fetch)
        blobs = {evidence.PREFIX + k[len(head) :]: v for k, v in source.items()}
    return blobs, {
        "head": entry["head_sha"],
        "run": entry["html_url"],
        "archive": manifest["pin"]["commit"],
        "table": hashfile(base / (phase + ".json")),
        "receipt": hashfile(path),
    }


def inspect(side, frames, ledger, phases, raw, fetch, admit, write=False):
    reports = {}
    rows = {}
    input_files = {}
    with act.linked(side, frames, ledger) as p:
        used = None
        for phase in phases:
            blobs, reports[phase] = batch_files(side, phase, p, raw, fetch, admit)
            table = json.loads((issue.DATA / (phase + ".json")).read_bytes())
            rows[phase] = act.validate_sheet(table, phase, ledger, p)
            if phase == "prepare":
                used = table["tools"]
                board = json.loads((issue.DATA / "fpga.json").read_bytes())
                ice = act.verify_ice(
                    ledger, p, board, (issue.DATA / "fpga.csv").read_bytes()
                )
                saved = evidence.NETS
                try:
                    evidence.NETS = issue.DATA / "network.json"
                    evidence.network(p, ice, board, blobs)
                finally:
                    evidence.NETS = saved
                ordinary, prior = act.planned(ledger, p)
            require(used == table["tools"], "tool drift")
            for t, m in p.JOBS:
                info = rows[phase][t, m]
                require(
                    {k: v for k, v in info.items() if k not in ("left", "right")}
                    == rows["prepare"][t, m]
                    and ("left" in info) == (phase == "left")
                    and ("right" in info) == (phase == "right"),
                    "remap or orientation drift",
                )
                if blobs is not None:
                    b = blobs[evidence.PREFIX + t + "_" + m + ".json"]
                    data = act.recipe(b, t, m, phase)
                    common = {
                        k: sha(v.encode())
                        for k, v in data.items()
                        if "/" not in k and not k.endswith(".log")
                    }
                    require(
                        input_files.setdefault((t, m), common) == common
                        and act.original.report(b, t, m, phase) == info,
                        "raw result differs",
                    )
            print("Reviewed", side, phase, len(p.JOBS), flush=True)
        if len(phases) > 1:
            act.verify_prior(ledger, p)
        if write and phases == ("prepare",):
            require(raw, "raw evidence required")
            g.store(act.original.NEXT, encoded(ordinary))
            g.store(issue.DATA / "partners.json", encoded(prior))
        tasks = list(p.TASKS)
        if len(phases) < 3:
            return {}, {}, reports, None
        aliases = judgment.check_aliases(rows, ice)
        groups = {k: {} for k in tasks}
        for t, m in p.JOBS:
            groups[t][m] = judgment.describe(
                rows["prepare"][t, m],
                ice[t, m],
                {k: rows[k][t, m] for k in ("left", "right")},
            )
            for field, v in ordinary["choices"][t]["cost"].items():
                require(groups[t][m][field] == v[m], "prediction drift")
        return groups, prior["cases"], reports, aliases


def summary(parts, ledger, rows, predictions, ids, alias):
    tasks = [t for batch in g.SLABS for t in parts[batch]["sample"]]
    require(
        len(tasks) == 88 and set(rows) == set(ledger["strategies"]) == set(predictions),
        "union",
    )
    data = score.evaluate(tasks, rows, ledger["strategies"], predictions)
    frame = []
    for t in tasks:
        for m in r.METHODS:
            frame.append({"task": t, "method": m, **rows[t][m]})
    csv = assess.csv_bytes(frame)
    report = {
        "schema": "sv-two-mappings-1",
        "evidence": "simulated_asic_layout",
        "physical": False,
        "approved": False,
        "protocol": g.PLAN,
        "programs": hashfile(control.ISSUED),
        "inputs": ids,
        "aliases": alias,
        "csv": sha(csv),
        "results": data,
    }
    return report, csv


def read(side=None, phase=None, raw=False, fetch=False, admit=False, write=False):
    require(
        (side is None) == (phase is None) and (not (write or admit or fetch) or raw),
        "give batch and phase together or inspect entire ledger",
    )
    frames, ledger = control.verify()
    phases = PHASES if not phase else tuple(dict.fromkeys(("prepare", phase)))
    outputs = {}
    assigned = {}
    receipts = {}
    alias = {}
    for s in (side,) if side else g.SLABS:
        group, prior, records, aliases = inspect(
            s, frames, ledger, phases, raw, fetch, admit, write
        )
        receipts[s] = records
        alias[s] = aliases
        require(not outputs.keys() & group.keys(), "overlapping tasks")
        outputs.update(group)
        assigned.update(prior)
    if side:
        return receipts
    report, csv = summary(frames, ledger, outputs, assigned, receipts, alias)
    if write:
        g.store(OUTCOME, encoded(report))
        g.store(g.TARGET / "outcomes.csv", csv)
    require(
        encoded(report) == OUTCOME.read_bytes()
        and (g.TARGET / "outcomes.csv").read_bytes() == csv,
        "revised score",
    )
    result = report["results"]
    print("COMPLETE", result["complete"], result["n"], result["unique_sources"])
    for k, v in result["policies"].items():
        print(k, v["mean_regret_pct"], v["complete_cases"]["max_pct"])
    for k, v in result["contrasts"].items():
        print(k, v["full_mean_delta_pp"], v["wins"], v["ties"], v["losses"])
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--batch", choices=g.SLABS)
    p.add_argument("--phase", choices=PHASES)
    for flag in ("raw", "fetch", "admit", "record"):
        p.add_argument("--" + flag, action="store_true")
    a = p.parse_args()
    read(a.batch, a.phase, a.raw or a.fetch, a.fetch, a.admit, a.record)
