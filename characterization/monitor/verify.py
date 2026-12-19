"""Replay the frozen voltage experiment. Only import from content-addressed runs."""

import argparse
import json
import re
import subprocess
from functools import lru_cache
from itertools import product

from asic.recurrence import archives
from characterization.carrier import console, pad_audit
from characterization.transient import integrity, simulator
from manufacturing.records import digest, formatted, require

from . import decks as d
from . import forecast as f
from . import independent, readout, run

BASE = f.HERE / "records"
INDEX = BASE / "index.json"
PIN = "4a650c2fdccfe5cc2c4eb7bcda527272692b8c290b1f16b0e95f3d468c2f6c05"
FREEZE = "13a2979749a63b0a5030a97af8c45654d4c1ef9d"
SOURCES = (
    ".github/workflows/reproduce.yml",
    "characterization/monitor/plan.md",
    "characterization/monitor/schedule.json",
    "characterization/carrier/console.md",
    *[
        s + ".py"
        for s in (
            "characterization/monitor/decks",
            "characterization/monitor/forecast",
            "characterization/monitor/run",
            "characterization/monitor/readout",
            "characterization/carrier/console",
            "characterization/carrier/startup",
            "characterization/carrier/matrix",
            "characterization/aliases/decks",
            "characterization/aliases/readout",
            "characterization/library",
            "characterization/transient/integrity",
            "characterization/transient/cone",
            "characterization/transient/reduce",
            "characterization/transient/sampling",
            "characterization/transient/simulator",
            "characterization/transient/journal",
            "asic/controlpreload/graph",
            "asic/fourway/delivery",
            "firmware/fourway",
            "firmware/one_tile",
            "asic/accumulator/study",
        )
    ],
)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=f.HERE.parents[1])


WORKFLOW = "f2de42437f933cfd85c76f3902f44ac2143527ca2a4b22eaa4176b991d3fb9cc"
CORNERS = "5a18e419d9f5b59cccecd38efeb555998beaf2bc37bc42cf39647651e0ce49bd"


def check_flow(first, current):
    """Permit only the separately pinned process-corners addition, never a wildcard."""
    require(digest(first) == WORKFLOW, "unknown registered wrapper")
    if first == current:
        return
    require(digest(current) == CORNERS, "unreviewed workflow")
    start = current.index(b"      - name: Verify the one-tile corner placements")
    stop = current.index(b"      - name: Sweep independent rows", start)
    extra = current[start:stop]
    require(
        extra.splitlines()[1] == b"        if: inputs.stage == 'process-corners'"
        and b"transient-preload" not in extra,
        "wrong conditional",
    )
    filtered = (
        (current[:start] + current[stop:])
        .replace(b"process-corners, ", b"")
        .replace(
            b"(inputs.stage == 'process-perimeter' || inputs.stage == 'process-corners')",
            b"inputs.stage == 'process-perimeter'",
        )
        .replace(b" || inputs.stage == 'process-corners'", b"")
        .replace(b"            build/carrier27/corners/reports\n", b"")
    )
    require(filtered == first, "change outside the separate layout job")


@lru_cache(maxsize=24)
def revision(commit):
    """A full Git history is required to check chronology in raw mode."""
    require(re.fullmatch("[a-f0-9]{40}", commit), "invalid acquisition hash")
    git("merge-base", "--is-ancestor", FREEZE, commit)
    workflow, *sources = SOURCES
    check_flow(
        git("show", FREEZE + ":" + workflow), git("show", commit + ":" + workflow)
    )
    initial = git("ls-tree", "-r", FREEZE, "--", *sources)
    require(
        len(initial.splitlines()) == len(sources)
        and initial == git("ls-tree", "-r", commit, "--", *sources),
        "acquisition sources changed after registration",
    )


def batches():
    return list(product(f.MODES, f.IDS, f.BATCHES))


def raw_trace(job, row, obs, body, fetch):
    trace = json.loads(body)
    deck, columns, metadata = d.program(*job, fetch=fetch)
    require(
        formatted(metadata) == formatted(row)
        and digest(deck.encode()) == row["input"]
        and columns == trace["columns"]
        and body == formatted(trace),
        "changed deck or trace",
    )
    data = simulator.parse(simulator.unpack(trace["trace"]), columns)
    require(
        formatted(run.outcome(data, trace, row)) == formatted(obs),
        "waveform disagreement",
    )
    independent.raw_audit(data, columns, row, obs)


def evaluate(key, receipt, report, material=None, fetch=False):
    mode, index, part = key
    book = d.read()
    jobs = d.jobs(*key)
    names = {d.identifier(*j): j for j in jobs}
    files = integrity.bind(receipt)
    integrity.versions(report["tools"])
    require(
        set(files) == {"pilot.json", run.SUMMARY, *[k + ".json" for k in names]}
        and report["schema"] == "sv-monitor-readings-1"
        and report["schedule"] == d.LOCK
        and report["console"] == console.policy()
        and report["timeout"] == run.LIMIT
        and report["extra_models"] == pad_audit.load()["extra_models"]
        and report["evidence"] == "simulated_sequential_closure"
        and (report["mode"], report["index"], report["batch"]) == key
        and report["physical"] is report["approved"] is False
        and set(report["records"]) == set(names)
        and set(report["responses"]) == set(f.BATCHES[part]),
        "wrong experiment or inventory",
    )
    if material is not None:
        revision(receipt["manifest"]["head_sha"])
    boundaries = 0
    for name, job in names.items():
        obs = report["records"][name]
        entry = book["jobs"][name]
        require(obs["waveform_sha256"] == files[name + ".json"], "unbound waveform")
        boundaries += independent.compact(entry, obs)
        if material is not None:
            raw_trace(
                job, entry, obs, material[integrity.PREFIX + name + ".json"], fetch
            )
    tag = f.TAGS[f.IDS.index(index)]
    for trial in f.BATCHES[part]:
        records = {
            q: report["records"][d.identifier(mode, tag, trial, q)] for q in d.QUALITY
        }
        setting = d.setting(mode, tag, trial)
        decision = report["responses"][trial]
        require(
            formatted(readout.combine(records, setting))
            == formatted(decision)
            == formatted(independent.consensus(setting, records)),
            "resolution verdict changed",
        )
    records = report["records"]
    return {
        "schema": "sv-voltage-batch-1",
        "schedule": d.LOCK,
        "physical": False,
        "approved": False,
        "evidence": "simulated_sequential_closure",
        "assignment": mode,
        "probe": tag,
        "batch": part,
        "run": receipt["pin"]["run"],
        "archive": receipt["pin"]["commit"],
        "head": receipt["manifest"]["head_sha"],
        "receipt": digest(formatted(receipt)),
        "traces": len(names),
        "printed_thresholds": boundaries,
        "samples": sum(r["rows"] for r in records.values()),
        "responses": report["responses"],
    }


def batch(mode, index, part, raw=False, fetch=False):
    key = (mode, index, part)
    require(key in batches(), "unregistered batch")
    folder = BASE.joinpath(*key)
    values, receipt = archives.read(
        d.STAGE, [run.SUMMARY], prefix=integrity.PREFIX, root=folder
    )
    require(
        (folder / (d.STAGE + ".json")).read_bytes() == formatted(receipt),
        "receipt serialization",
    )
    files = archives.raw(receipt, d.STAGE, fetch) if raw or fetch else None
    result = evaluate(key, receipt, values[run.SUMMARY], files, fetch)
    print(
        "VERIFIED",
        *key,
        result["run"],
        result["traces"],
        "traces",
        result["samples"],
        "rows",
        result["printed_thresholds"],
        "thresholds requiring raw review",
        flush=True,
    )
    return result


def retain(mode, index, part, run_id, commit, fetch=False):
    """Validate before appending a compact projection to the repository."""
    require(PIN is None and not INDEX.exists(), "published matrix is closed")
    key = (mode, index, part)
    require(key in batches(), "unknown batch")
    folder = BASE.joinpath(*key)
    require(not folder.exists(), "batch already retained")
    receipt, raw = archives.seal(run_id, commit, d.STAGE)
    report = json.loads(raw[integrity.PREFIX + run.SUMMARY])
    checked = evaluate(key, receipt, report, raw, fetch)
    archives.retain(
        receipt, d.STAGE, raw, [run.SUMMARY], prefix=integrity.PREFIX, root=folder
    )
    require(formatted(batch(*key)) == formatted(checked), "failed retained projection")


def matrix(raw=False, fetch=False, record=False):
    items = {"/".join(k): batch(*k, raw=raw, fetch=fetch) for k in batches()}
    vals = items.values()
    require(
        len(items)
        == len({e["run"] for e in vals})
        == len({e["archive"] for e in vals})
        == 20
        and sum(e["traces"] for e in vals) == 100
        and sum(len(e["responses"]) for e in vals) == 50,
        "matrix coverage",
    )
    body = formatted(items)
    if record:
        require(PIN is None, "closed experiment")
        with INDEX.open("xb") as out:
            out.write(body)
    else:
        require(PIN == digest(body), "unknown matrix")
    require(body == INDEX.read_bytes(), "different matrix")
    print("INDEX", digest(body))
    return items


def locked():
    raw = INDEX.read_bytes()
    require(PIN is not None and digest(raw) == PIN, "changed outcomes")
    return json.loads(raw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--record", action="store_true")
    group.add_argument("--batch", nargs=3)
    group.add_argument("--retain", nargs=5)
    args = parser.parse_args()
    if args.retain:
        retain(*args.retain, fetch=args.fetch)
    elif args.batch:
        result = batch(*args.batch, raw=args.raw, fetch=args.fetch)
        if PIN is not None:
            require(
                formatted(result) == formatted(locked()["/".join(args.batch)]),
                "changed batch",
            )
    else:
        matrix(args.raw, args.fetch, args.record)
