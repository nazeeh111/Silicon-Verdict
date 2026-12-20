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
}


def capture(run, cache=None):
    rev, jobs = RUNS[run]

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
        require(
            job["conclusion"] == "success"
            and job["status"] == "completed"
            and job["head_sha"] == rev
            and job["run_id"] == int(run)
            and job["name"] == f"expanded ({mode})",
            "incomplete job",
        )
        for title in (
            "Replay the frozen address order on both carriers",
            "Restore the expanded public shuttle configuration and verify the placer",
        ):
            (step,) = [s for s in job["steps"] if s["name"] == title]
            require(step["conclusion"] == "success", "missing step")
        notes = take(str(number), f"check-runs/{number}/annotations")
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


def offline(raw):
    """Reconstruct every additional receipt given its reported executable hash."""
    doc = json.loads(raw)
    sources = {}
    for run, (_, jobs) in RUNS.items():
        sources[run] = {}
        for mode in jobs:
            sources[run][mode] = {}
            for study in a.STUDIES:
                data = a.receipt.snapshot(a.ROOT / mode / study)
                receipt = json.loads(data["receipt.json"])
                evidence = doc["additional"][run]["comparisons"][mode]["observations"][
                    study
                ]
                receipt["image"]["compiled_sha256"] = evidence["image"]
                data["receipt.json"] = formatted(receipt)
                sources[run][mode][study] = data
    require(summarize(sources) == raw, "corrupted rebuild report")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--cache", type=Path, nargs="+")
    cli.add_argument("--save", action="store_true")
    args = cli.parse_args()
    require(not (args.fetch and args.cache), "one source")
    if args.fetch or args.cache:
        folders = args.cache or [None] * len(RUNS)
        jobs = {
            run: capture(run, root) for run, root in zip(RUNS, folders, strict=True)
        }
        snapshot = summarize(jobs)
        if args.save:
            with ROOT.open("xb") as f:
                f.write(snapshot)
        require(ROOT.read_bytes() == snapshot, "different public receipts")
    else:
        require(not args.save, "source required")
    offline(ROOT.read_bytes())
    print(
        "Verified", len(RUNS), "additional executions. Functional comparison only. HOLD"
    )
