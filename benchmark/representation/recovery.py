"""Recover diagnostics from the eight failed jobs. This module never runs EDA.

The original working input and route locks are checked and unchanged. A failure
receipt is never passed to the success-only reader or relabelled as success.
"""

import argparse
import importlib.util
import json
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import evidence
import frame as f
import route_lock
import verdict

# isort: split
from manufacturing.records import tree

FROZEN = "7773158ebb6175831e3c70b77dbe7e28940771cb"
FAILURES = "157865a9c1fe7b2741531e1b4b5521c656cf1ae0dd0cf5019d34f47a12bd95b0"
ISSUED = "eb95d77227428928416e933ecdc725ed3ee2bed7027fbf6be01071e90608ebe4"
META = {
    "diagnostic_only": True,
    "official": "withheld",
    "physical": False,
    "approved": False,
}
OUT = f.DATA / "recovered"
BASE = f.DATA / "attempts.json"
ORIGIN = "https://github.com/nazeeh111/Silicon-Verdict/actions/runs/"
run = evidence.run
require = f.require
STAGES = f.STAGES[1:]


def attempts():
    require(
        route_lock.verify() == ISSUED and f.hashfile(BASE) == FAILURES,
        "different issued material",
    )
    log = json.loads(BASE.read_bytes())
    entries = log["phases"]
    require(
        log["source"] == FROZEN
        and all(log[k] == v for k, v in META.items())
        and set(entries) == set(STAGES)
        and all(
            len({x[k] for x in entries.values()}) == 8 for k in ("job", "run", "commit")
        ),
        "assignment",
    )
    for row in entries.values():
        require(
            row["conclusion"] == "failure"
            and row["completed"] == 160
            and row["module"] == "benchmark/mirror/net_check.py"
            and row["line"] == 64
            and row["first_completion_utc"]
            < row["last_completion_utc"]
            < row["error_utc"]
            and row["error"]
            == "AttributeError: module 'binding' has no attribute 'sha'",
            "failure mode",
        )
    return entries


@contextmanager
def reader():
    """Resolve precisely the locked sibling used by the original SPEF checker."""
    script = f.HERE.parent / "mirror" / "binding.py"
    path = Path(run.net_check.__file__).resolve()
    require(
        script == path.with_name("binding.py")
        and f.hashfile(script)
        == json.loads((f.HERE / "inputs.json").read_bytes())[
            "benchmark/mirror/binding.py"
        ],
        "unaudited binding",
    )
    spec = importlib.util.spec_from_file_location("presentation_mirror_binding", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    require(module.sha(b"probe") == f.sha(b"probe"), "missing digest helper")
    with patch.object(run.net_check, "binding", module):
        yield


def receipt(entry, manifest):
    return {
        **META,
        "manifest": manifest,
        "pin": {
            "run": str(entry["run"]),
            "commit": entry["commit"],
            "manifest_sha256": f.sha(f.encoded(manifest)),
        },
    }


def inventory(phase, meta, jobs, entry):
    m = meta["manifest"]
    require(meta == receipt(entry, m), "receipt provenance")
    expected = {evidence.PREFIX + run.job_name(j) + ".json" for j in jobs}
    require(
        m["path"] == ".github/workflows/reproduce.yml"
        and m["conclusion"] == "failure"
        and m["run_attempt"] == 1
        and m["head_sha"] == FROZEN
        and m["html_url"] == ORIGIN + str(entry["run"])
        and m["created_at"][:19] <= entry["first_completion_utc"][:19]
        and m["updated_at"][:19] >= entry["error_utc"][:19]
        and len(m["artifacts"]) == 1
        and m["artifacts"][0]["selected"] == 160
        and m["artifacts"][0]["name"] == "audit-presentation-" + phase + "-" + FROZEN
        and set(m["files"]) == expected
        and len(expected) == 160,
        "different original job",
    )
    return m["files"]


def publish(path, blob, write):
    if write and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as sink:
            sink.write(blob)
    require(path.read_bytes() == blob, "different retained data " + path.name)


def paths(phase):
    return OUT / (phase + "-receipt.json"), OUT / (phase + ".json")


def restored_from_raw(phase, entry, jobs, previous, fetch):
    payload = tree(entry["commit"], fetch)
    manifest = payload.pop("manifest.json")
    payload.pop("README.md")
    meta = receipt(entry, json.loads(manifest))
    records = inventory(phase, meta, jobs, entry)
    require(
        meta["pin"]["manifest_sha256"] == f.sha(manifest)
        and {k: f.sha(b) for k, b in payload.items()} == records,
        "untrusted or incomplete raw tree",
    )
    observed = {}
    with reader():
        for job in jobs:
            k = run.job_name(job)
            blob = payload[evidence.PREFIX + k + ".json"]
            observed[k] = run.decode(job, phase, blob, previous[k])
    panel = {
        **META,
        "before": route_lock.FORECAST,
        "phase": phase,
        "observations": observed,
    }
    return meta, panel


def verify_phase(phase, entry, jobs, previous, raw=False, fetch=False, write=False):
    rec, tab = paths(phase)
    if raw or fetch:
        meta, table = restored_from_raw(phase, entry, jobs, previous, fetch)
        # Use the on-disk JSON types for all comparisons, including path tuples.
        table = json.loads(f.encoded(table))
    else:
        meta, table = (json.loads(path.read_bytes()) for path in (rec, tab))
    items = inventory(phase, meta, jobs, entry)
    observations = table["observations"]
    require(
        table
        == {
            **META,
            "phase": phase,
            "before": route_lock.FORECAST,
            "observations": observations,
        }
        and set(observations) == set(previous),
        "diagnostic label or panel changed",
    )
    for job in jobs:
        key = run.job_name(job)
        row = observations[key]
        require(
            row["snapshot"] == items[evidence.PREFIX + key + ".json"], "unbound output"
        )
        require(
            "failure" not in row
            and row["presentation"] == previous[key]["identities"][phase.split("-")[0]]
            and row["issues"] == run.judgment.qualify(row["routed"]),
            "missing result or changed eligibility",
        )
    publish(rec, f.encoded(meta), write)
    publish(tab, f.encoded(table), write)
    print(
        phase,
        len(observations),
        "retained",
        sum(bool(x["issues"]) for x in observations.values()),
        "unqualified",
        "raw" if raw or fetch else "table",
        flush=True,
    )
    return observations


def index():
    return {
        **META,
        "attempts": FAILURES,
        "forecast": route_lock.FORECAST,
        "protocol": ISSUED,
        "source": FROZEN,
        "trials": {
            phase: {p.name: f.hashfile(p) for p in paths(phase)} for phase in STAGES
        },
    }


def score(book, panels, write):
    source = index()
    pin = f.encoded(source)
    publish(OUT / "evidence.json", pin, write)
    decisions = json.loads(run.PREDICTIONS.read_bytes())["decisions"]
    header, details = verdict.analyse(book, decisions, panels)
    # Explicitly label the entire derived table. Keep the pre-specified loss
    # calculations as written, including any electrical exclusions.
    label = {
        **META,
        "evidence_sha256": f.sha(pin),
        "status": "recovered_after_reader_failure",
    }
    body = f.encoded(verdict.clean({**details, **label}))
    publish(OUT / "task-results.json", body, write)
    output = f.encoded(verdict.clean({**header, **label, "detail_sha256": f.sha(body)}))
    publish(OUT / "results.json", output, write)
    print(f.sha(output), header["inventory"], flush=True)
    print(
        "Original jobs failed. Diagnostic only. No physical validation. HOLD.",
        flush=True,
    )


def main(phase="all", raw=False, fetch=False, write=False):
    schedule = attempts()
    book = f.read()
    previous = run.verify(book)["observations"]
    panels = {"map": previous}
    with run.register(book) as jobs:
        for k in STAGES if phase == "all" else [phase]:
            panels[k] = verify_phase(k, schedule[k], jobs, previous, raw, fetch, write)
    if phase == "all":
        score(book, panels, write)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", nargs="?", choices=("all", *STAGES), default="all")
    opt = parser.add_mutually_exclusive_group()
    opt.add_argument(
        "--fetch",
        action="store_true",
        help="obtain the published report commits and decode each",
    )
    opt.add_argument("--raw", action="store_true", help="decode from local Git objects")
    parser.add_argument(
        "--retain",
        action="store_true",
        help="write missing diagnostics, never overwrite",
    )
    args = parser.parse_args()
    main(args.stage, args.raw, args.fetch, args.retain)
