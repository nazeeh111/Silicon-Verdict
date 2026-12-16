"""Bind input roles, aggregate results, raw reports and irreversible job identities."""

import argparse
import json
import re

import fixture as run
import frame as f
from frame import BOOK, DATA, METHODS, STAGES, encoded, hashfile, require, sha

# isort: split
from asic.recurrence import archives

PREFIX = "audit/representation/records/"
ROSTER = DATA / "dispatch.json"
LOCK = DATA / "evidence.json"


def registration():
    out = {}
    for path in [ROSTER, DATA / "routing.json"]:
        if path.exists():
            group = json.loads(path.read_bytes())
            require(
                group["book"] == hashfile(BOOK)
                and group["approved"] is group["physical"] is False
                and group["protocol"] == f.PLAN
                and group["inputs"] == hashfile(f.HERE / "inputs.json"),
                "registration changed",
            )
            items = group["runs"]
            if path == ROSTER:
                require(
                    set(items) == {"map"} and group["forecast"] is None,
                    "wrong first stage",
                )
            else:
                require(
                    group["forecast"] == hashfile(run.PREDICTIONS)
                    and set(items) == set(STAGES[1:]),
                    "unissued predictions",
                )
            out.update(items)
    require(
        "map" in out and len({v["run"] for v in out.values()}) == len(out),
        "duplicate or absent assignment",
    )
    return out


def files_for(phase, book):
    jobs = [(t, m) for t in book["sample"] + book["stress"] for m in METHODS]
    paths = {run.job_name(j) + ".json" for j in jobs} | {"panel.json"}
    if phase == "map":
        paths |= {run.journal.status(j) for j in jobs}
        paths |= {run.signals.name(*j) for j in jobs} | {"network.json", "fpga.json"}
    return {PREFIX + k for k in paths}


def provenance(phase, book, meta, doc, prior=None):
    if run.PREDICTIONS.exists() or phase != "map":
        import route_lock

        route_lock.verify()
    manifest = archives.check(meta, "presentation-" + phase)
    expected = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    require(sha(expected) == meta["pin"]["manifest_sha256"], "manifest digest")
    schedule = registration()[phase]
    require(
        meta["pin"]["run"] == schedule["run"]
        and manifest["created_at"] == schedule["created"]
        and manifest["head_sha"] == schedule["head"]
        and manifest["updated_at"] == schedule["finished"],
        "foreign job",
    )
    require(
        set(manifest["files"]) == files_for(phase, book)
        and sha(encoded(doc)) == manifest["files"][PREFIX + "panel.json"],
        "mismatched evidence inventory",
    )
    require(
        doc["phase"] == phase
        and doc["approved"] is doc["physical"] is False
        and doc["evidence"] == "modeled_asic"
        and doc["source"] == hashfile(BOOK)
        and doc["tools"]["image"] == run.engine.IMAGE,
        "wrong program or toolchain",
    )
    rows = doc["observations"]
    pre = phase == "map"
    if pre:
        require(
            prior is None and doc["before"] is None, "prior observations in first stage"
        )
        run.decisions.choices(book, rows)
    else:
        require(
            prior is not None
            and doc["before"] == hashfile(run.PREDICTIONS)
            and doc["tools"] == prior["tools"],
            "changed mapping or forecast",
        )
    return manifest


def validate(phase, book, meta, doc, prior=None, files=None):
    manifest = provenance(phase, book, meta, doc, prior)
    pre = phase == "map"
    rows = doc["observations"]
    with run.register(book) as jobs:
        require(set(rows) == {run.job_name(j) for j in jobs}, "panel size")
        if files is not None and pre:
            ice = json.loads(files[PREFIX + "fpga.json"])
            network = json.loads(files[PREFIX + "network.json"])
            require(
                ice["approved"] is ice["physical"] is False
                and ice["source"] == hashfile(BOOK)
                and set(ice["trials"]) == set(rows) == set(network),
                "different FPGA jobs",
            )
        for job in jobs:
            key = run.job_name(job)
            obj = rows[key]
            before = None if pre else prior["observations"][key]
            if files is not None:
                derived = run.decode(job, phase, files[PREFIX + key + ".json"], before)
                if pre:
                    run.journal.check(
                        job,
                        files[PREFIX + run.journal.status(job)],
                        files[PREFIX + run.signals.name(*job)],
                    )
                    item = ice["trials"][key]
                    report = run.check_ice(
                        job, item, files[PREFIX + run.signals.name(*job)]
                    )
                    require(
                        network[key] == json.loads(encoded(report)),
                        "different gate verification",
                    )
                    derived["fpga"] = item["row"]
                require(
                    obj == json.loads(encoded(derived)), "incorrect raw summary " + key
                )
            if not pre:
                require(
                    obj["snapshot"] == manifest["files"][PREFIX + key + ".json"],
                    "different diagnostic",
                )
                if "failure" in obj:
                    require(
                        set(obj) == {"snapshot", "failure"} and obj["failure"],
                        "unidentified missing data",
                    )
                else:
                    require(
                        obj["presentation"] == before["identities"][phase.split("-")[0]]
                        and obj["issues"] == run.judgment.qualify(obj["routed"]),
                        "changed endpoints or limits",
                    )
    return manifest


def names(phase):
    return DATA / (phase + "-receipt.json"), DATA / (phase + ".json")


def issue(phase, commit):
    book = run.full()
    receipt, table = names(phase)
    earlier = None if phase == "map" else run.verify(book)
    meta, raw = archives.seal(
        registration()[phase]["run"], commit, "presentation-" + phase
    )
    body = raw[PREFIX + "panel.json"]
    doc = json.loads(body)
    # The hosted job checked the raw outputs before publication. Authenticate them
    # here. Full independent recomputation can run on each host with --raw.
    validate(phase, book, meta, doc, earlier)
    for dest, data in ((receipt, encoded(meta)), (table, body)):
        if not dest.exists():
            with dest.open("xb") as sink:
                sink.write(data)
        require(dest.read_bytes() == data, "conflicting record")
    print(
        phase,
        hashfile(receipt),
        hashfile(table),
        len(doc["observations"]),
        "HOLD",
        flush=True,
    )


def check(phase, raw=False, fetch=False):
    if fetch:
        import route_lock

        route_lock.verify()
    book = run.full()
    receipt, table = names(phase)
    earlier = None if phase == "map" else run.verify(book)
    meta = json.loads(receipt.read_bytes())
    if phase == "map" and run.PREDICTIONS.exists():
        run.verify(book)
    if LOCK.exists():
        refs = json.loads(LOCK.read_bytes())
        require(refs == index(), "stale record index")
    src = archives.raw(meta, "presentation-" + phase, fetch) if raw or fetch else None
    doc = json.loads(table.read_bytes())
    validate(phase, book, meta, doc, earlier, src)
    print(
        phase,
        hashfile(table),
        "full" if src is not None else "retained",
        "HOLD",
        flush=True,
    )
    return doc


def index():
    return {
        "physical": False,
        "approved": False,
        "represents": "simulation",
        "trials": {k: {name.name: hashfile(name) for name in names(k)} for k in STAGES},
        "forecast": hashfile(run.PREDICTIONS),
        "maps": hashfile(ROSTER),
        "layouts": hashfile(DATA / "routing.json"),
        "inputs": hashfile(f.HERE / "inputs.json"),
    }


def predict():
    check("map")
    _, forecast = run.inputs(run.full())
    with run.PREDICTIONS.open("xb") as out:
        out.write(encoded(forecast))
    require(run.PREDICTIONS.read_bytes() == encoded(forecast), "forecast issue")
    print("Issued", hashfile(run.PREDICTIONS), "before layout")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("phase", choices=(*STAGES, "predict", "seal"))
    op = cli.add_mutually_exclusive_group()
    op.add_argument("--retain")
    op.add_argument("--raw", action="store_true")
    op.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    if args.phase in ("predict", "seal"):
        require(not (args.raw or args.retain or args.fetch), "one action only")
        if args.phase == "predict":
            predict()
        else:
            for phase in STAGES:
                check(phase)
            with LOCK.open("xb") as handle:
                handle.write(encoded(index()))
            print("Sealed all phases", hashfile(LOCK))
    elif args.retain:
        require(re.fullmatch("[0-9a-f]{40}", args.retain), "expected SHA")
        issue(args.phase, args.retain)
    else:
        check(args.phase, args.raw, args.fetch)
