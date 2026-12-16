"""Authenticate GitHub runs and freeze map-only choices before placement."""

import argparse
import datetime
import json
import re

import capture
import cohort as c
import freeze_cutoff

# isort: split
from asic.recurrence import archives

f = c.f
p = c.policy
need = c.require
run = c.run
FIRST = "4f0dcf5b29b84c9065cce00c8cd6f005349a5765"
MAP = "49840655485"
BEFORE = "4c6b985e6de6bf28ea902c1f7e6bb44c2556d64e8680cbae9f1bf9d330f480ea"
PREFIX = "audit/cutoff/records/"
SECOND = c.HERE / "forecast-inputs.json"
ASSIGNED = c.DATA / "routing.json"
LOCK = c.DATA / "index.json"


def read(path):
    return json.loads(path.read_bytes())


def paths(phase):
    return c.DATA / (phase + "-receipt.json"), c.DATA / (phase + ".json")


def public_job(phase):
    if phase == "map":
        return FIRST, MAP
    doc = read(ASSIGNED)
    need(
        set(doc["jobs"]) == set(p.CONTEXTS)
        and doc["forecast"] == f.hashfile(c.DECISIONS)
        and doc["second"] == f.hashfile(SECOND)
        and doc["approved"] is doc["physical"] is False
        and len({item["run"] for item in doc["jobs"].values()}) == 4
        and MAP not in {item["run"] for item in doc["jobs"].values()},
        "route assignments",
    )
    return doc["jobs"][phase]["source"], doc["jobs"][phase]["run"]


def job_files(phase, jobs):
    paths = {run.job_name(j) + ".json" for j in jobs} | {"panel.json"}
    if phase == "map":
        paths.update({run.journal.status(j) for j in jobs})
        paths.update({run.signals.name(*j) for j in jobs})
        paths.update(["fpga.json", "checked.json"])
    return {PREFIX + name for name in paths}


def identity(phase, meta, blob, jobs, prior):
    first = phase == "map"
    origin, run_id = public_job(phase)
    manifest = archives.check(meta, "cutoff-" + phase)
    need(
        meta["pin"]["run"] == run_id
        and manifest["head_sha"] == origin
        and meta["pin"]["manifest_sha256"] == f.sha(f.encoded(manifest))
        and set(manifest["files"]) == job_files(phase, jobs)
        and manifest["artifacts"][0]["selected"] == len(manifest["files"])
        and manifest["files"][PREFIX + "panel.json"] == f.sha(blob),
        "workflow authenticity",
    )
    record = json.loads(blob)
    need(
        record["phase"] == phase
        and record["book"] == f.hashfile(c.BOOK)
        and record["inputs"] == BEFORE
        and record["tools"]["image"] == run.engine.IMAGE
        and record["physical"] is record["approved"] is False
        and record["scope"] == c.FACTS["scope"]
        and set(record["observations"]) == {run.job_name(j) for j in jobs}
        and len(jobs) == 440,
        "panel membership",
    )
    if first:
        need(prior is None and record["before"] is None, "layout at preparation")
    else:
        source = read(ASSIGNED)["jobs"][phase]
        first_end = read(paths("map")[0])["manifest"]["updated_at"]
        need(
            record["before"] == f.hashfile(c.DECISIONS)
            and prior["tools"] == record["tools"]
            and source["created"] == manifest["created_at"]
            and source["finished"] == manifest["updated_at"]
            and datetime.datetime.fromisoformat(first_end)
            < datetime.datetime.fromisoformat(source["created"]),
            "wrong forecast or toolchain",
        )
    return record


def audit(phase, book, prior=None, raw=False, fetch=False, retain=None):
    need(freeze_cutoff.verify() == BEFORE, "different experiment")
    rec, tab = paths(phase)
    tag = "cutoff-" + phase
    if retain:
        need(
            not (fetch or raw) and re.fullmatch(r"[a-f0-9]{40}", retain),
            "explicit publication only",
        )
        meta, files = archives.seal(public_job(phase)[1], retain, tag)
        blob = files[PREFIX + "panel.json"]
    else:
        meta = read(rec)
        blob = tab.read_bytes()
        files = archives.raw(meta, tag, fetch) if raw or fetch else None
    first = phase == "map"
    inspect = files is not None and not retain
    with capture.assigned(book) as jobs:
        record = identity(phase, meta, blob, jobs, prior)
        rows = record["observations"]
        if first:
            run.decisions.choices(book, rows)
        if first and inspect:
            verified = json.loads(files[PREFIX + "checked.json"])
            logic = json.loads(files[PREFIX + "fpga.json"])
            need(
                logic["book"] == f.hashfile(c.BOOK)
                and logic["physical"] is logic["approved"] is False
                and set(logic["jobs"]) == set(verified) == set(rows),
                "FPGA roster",
            )
        for j in jobs:
            key = run.job_name(j)
            obj = rows[key]
            filename = PREFIX + key + ".json"
            need(
                obj["snapshot"] == meta["manifest"]["files"][filename]
                and "failure" not in obj,
                "missing or foreign snapshot",
            )
            previous = None if first else prior["observations"][key]
            if not first:
                need(
                    obj["presentation"] == previous["identities"][phase.split("-")[0]]
                    and obj["issues"] == run.judgment.qualify(obj["routed"]),
                    "different placement",
                )
            if inspect:
                calculated = run.decode(j, phase, files[filename], previous)
                if first:
                    item = logic["jobs"][key]
                    stats = capture.check_one(
                        j,
                        item,
                        files[PREFIX + run.signals.name(*j)],
                        files[PREFIX + run.journal.status(j)],
                    )
                    need(
                        f.encoded(stats) == f.encoded(verified[key]),
                        "logic verification",
                    )
                    calculated.update(fpga=item["row"], snapshot=f.sha(files[filename]))
                need(
                    f.encoded(obj) == f.encoded(calculated),
                    "incorrect parsed record " + key,
                )
    c.keep(rec, meta, bool(retain))
    c.keep(tab, record, bool(retain))
    print(
        "Checked",
        phase,
        f.hashfile(tab),
        "raw" if inspect else "retained",
        len(rows),
        "programs",
        flush=True,
    )
    return record


def second_inputs():
    files = [
        *paths("map"),
        c.BOOK,
        c.FIT,
        c.DECISIONS,
        c.HERE / "inputs.json",
        c.HERE / "receipts_cutoff.py",
        c.HERE / "decision_score.py",
        c.HERE / "test_decisions.py",
    ]
    return {k.relative_to(c.HERE).as_posix(): f.hashfile(k) for k in files}


def verify_forecast(book, fit, raw=False, fetch=False):
    need(read(SECOND) == second_inputs(), "different published prediction inputs")
    previous = audit("map", book, raw=raw, fetch=fetch)
    c.keep(
        c.DECISIONS,
        c.issue_choices(
            book, fit, previous["observations"], f.hashfile(paths("map")[0])
        ),
    )
    return previous


def index():
    return {
        **c.FACTS,
        "input": BEFORE,
        "issued": f.hashfile(SECOND),
        "schedule": f.hashfile(ASSIGNED),
        "runs": {s: {q.name: f.hashfile(q) for q in paths(s)} for s in c.STAGES},
    }


def all_tables(write=False):
    book, fit = c.read()
    pre = verify_forecast(book, fit)
    panels = {s: audit(s, book, pre)["observations"] for s in p.CONTEXTS}
    c.keep(LOCK, index(), write)
    return book, fit, read(c.DECISIONS), panels


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=(*c.STAGES, "issue", "freeze", "seal"))
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--fetch", action="store_true")
    mode.add_argument("--raw", action="store_true")
    mode.add_argument("--retain")
    a = cli.parse_args()
    if a.action not in c.STAGES:
        need(not (a.fetch or a.raw or a.retain), "unknown use")
    if a.action == "seal":
        all_tables(True)
        print("Complete inventory", f.hashfile(LOCK))
    else:
        plan, trained = c.read()
        if a.action in ("issue", "freeze"):
            need(not ASSIGNED.exists(), "forecast after dispatch")
            prep = audit("map", plan)
            chosen = c.issue_choices(
                plan, trained, prep["observations"], f.hashfile(paths("map")[0])
            )
            c.keep(c.DECISIONS, chosen, a.action == "issue")
            if a.action == "freeze":
                c.keep(SECOND, second_inputs(), True)
                verify_forecast(plan, trained)
            print("Issued choices", f.hashfile(c.DECISIONS))
        elif a.action == "map":
            if SECOND.is_file():
                need(not a.retain, "preparation already issued")
                verify_forecast(plan, trained, a.raw, a.fetch)
            else:
                audit("map", plan, None, a.raw, a.fetch, a.retain)
        else:
            prep = verify_forecast(plan, trained)
            audit(a.action, plan, prep, a.raw, a.fetch, a.retain)
