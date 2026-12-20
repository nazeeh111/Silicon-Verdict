"""Compare independent Linux executions without pooling measurements or guessing causes."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import archive as a

ROOT = a.HERE / "rebuilds.json"
RUNS = {
    "50685223670": (
        "77b979cffc4bd7ff7ba6d9415348dc66ebd403de",
        {"ideal": 156411160730, "cells": 156411160939, "routed": 156411160956},
    ),
    "50687199037": (
        "995b4a4f3b69b0dbf1279993bdf4774f4e5909f4",
        {"ideal": 156417989818, "cells": 156417990006, "routed": 156417989981},
    ),
}
STEPS = (
    "Restore the expanded public shuttle configuration and verify the placer",
    "Replay the frozen address order on both carriers",
)
NOTICE_DIR = a.HERE / "notices"
EXTRACTS = {
    "50685223670": "d66d5246d10b4c92ea1ffe39cbac23ea1aa8d8fabb61409dc38d9acc0404f5ab",
    "50687199037": "15e15b71eafe87cfddda6a16cd18780245f4f0c22c259a6bc17daaf36d335d66",
}


def job_fields(run, mode):
    rev, jobs = RUNS[run]
    job = jobs[mode]
    return {
        "id": job,
        "name": f"expanded ({mode})",
        "head_sha": rev,
        "run_id": int(run),
        "html_url": f"https://github.com/{a.old.REPO}/actions/runs/{run}/job/{job}",
        "status": "completed",
        "conclusion": "success",
        "steps": [{"name": n, "conclusion": "success"} for n in STEPS],
    }


def capture(run, cache=None):
    """Keep the public identification fields, two step outcomes and original notices."""
    _, jobs = RUNS[run]

    def take(name, route):
        return (
            json.loads((cache / (name + ".json")).read_bytes())
            if cache
            else a.old.read_api(route)
        )

    tasks = take("jobs", f"actions/runs/{run}/jobs")["jobs"]
    results = {}
    for mode, number in jobs.items():
        (job,) = [j for j in tasks if j["id"] == number]
        record = {k: job[k] for k in job_fields(run, mode) if k != "steps"}
        record["steps"] = []
        for title in STEPS:
            (step,) = [s for s in job["steps"] if s["name"] == title]
            record["steps"].append({k: step[k] for k in ("name", "conclusion")})
        notes = take(str(number), f"check-runs/{number}/annotations")
        record["notices"] = sorted(
            (
                {k: n[k] for k in ("title", "annotation_level", "message")}
                for n in notes
                if (n.get("title") or "").startswith("AddressReplay")
            ),
            key=lambda n: n["title"],
        )
        results[mode] = record
    return formatted(results)


def decode(run, data):
    collection = json.loads(data)
    require(
        data == formatted(collection) and set(collection) == set(RUNS[run][1]),
        "models or encoding",
    )
    results = {}
    for mode, row in collection.items():
        notes = row.pop("notices")
        require(formatted(row) == formatted(job_fields(run, mode)), "wrong job or step")
        require(
            all(
                set(n) == {"title", "annotation_level", "message"}
                and n["title"].startswith("AddressReplay ")
                for n in notes
            ),
            "foreign fragment",
        )
        require(notes == sorted(notes, key=lambda n: n["title"]), "fragment order")
        raw = a.receipt.unpack(notes, prefix="AddressReplay", members=a.PARTS)
        results[mode] = {
            study: {k: raw[study, k] for k in a.run.OBSERVATIONS} for study in a.STUDIES
        }
    return results


def compare(old, new):
    base = json.loads(old)
    replay = json.loads(new)
    first = base["image"].pop("compiled_sha256")
    second = replay["image"].pop("compiled_sha256")
    require(formatted(replay) == formatted(base), "additional build difference")
    return {"image": second, "receipt": digest(new), "same_image": first == second}


def summarize(sources):
    expected = a.offline()
    body = {}
    for run, (rev, jobs) in RUNS.items():
        observed = sources[run]
        checks = {}
        for mode, id_number in jobs.items():
            details = {}
            for study in a.STUDIES:
                item = observed[mode][study]
                prior = expected[mode][study]
                a.validate(study, mode, item, historical=False)
                require(
                    all(prior[k] == item[k] for k in ("captures.bin", "run.log")),
                    "different readings",
                )
                details[study] = compare(prior["receipt.json"], item["receipt.json"])
            checks[mode] = {"job": id_number, "observations": details}
        body[run] = {"revision": rev, "comparisons": checks}
    return formatted(
        {"reference": a.RUN, "additional": body, "devices": 0, "decision": "HOLD"}
    )


def verify(bundles):
    require(set(bundles) == set(RUNS), "missing run")
    return summarize({run: decode(run, data) for run, data in bundles.items()})


def offline(raw, folder=NOTICE_DIR):
    a.old.inventory(folder, [run + ".json" for run in RUNS])
    bundles = {run: (folder / (run + ".json")).read_bytes() for run in RUNS}
    require(
        {k: digest(v) for k, v in bundles.items()} == EXTRACTS, "edited notice archive"
    )
    report = verify(bundles)
    require(report == raw, "corrupted rebuild report")
    return bundles


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group()
    source.add_argument("--fetch", action="store_true")
    source.add_argument(
        "--cache",
        type=Path,
        nargs=len(RUNS),
        metavar="DIR",
        help="one public API cache per run, in registration order",
    )
    cli.add_argument(
        "--export",
        type=Path,
        help="write the verified public extracts to a new directory",
    )
    args = cli.parse_args()
    if args.fetch or args.cache:
        folders = args.cache or [None] * len(RUNS)
        jobs = {
            run: capture(run, root) for run, root in zip(RUNS, folders, strict=True)
        }
        if args.export:
            snapshot = verify(jobs)
            args.export.mkdir(exist_ok=False)
            folder = args.export / "notices"
            folder.mkdir()
            for run, data in jobs.items():
                (folder / (run + ".json")).write_bytes(data)
            (args.export / ROOT.name).write_bytes(snapshot)
            print("Wrote verified extracts to", args.export)
        else:
            require(offline(ROOT.read_bytes()) == jobs, "different public notices")
            print("Original job records match the retained notices")
    else:
        require(not args.export, "choose --fetch or --cache for export")
        offline(ROOT.read_bytes())
    print("Decoded", len(RUNS), "additional runs. Functional comparison only. HOLD")
