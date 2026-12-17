"""Close and independently replay the full enrolled inventory.

Require a named disposition for each missing or interrupted attempt. Trust no
precomputed score or supplied electronic identity. No device is accessed.
"""

from collections import defaultdict
from itertools import pairwise

from ..feedback import protocol
from ..fourway import capture, plan
from ..model import digest, dumps, loads, names, require, sha, utc
from ..recording import environment, line, tracefile
from . import roster


def interrupted(folder, f, pin):
    """Authenticate a prefix emitted by Recorder, including its failing event."""
    files = {roster.regular(p).name: sha(p) for p in roster.directory(folder).iterdir()}
    require("events.jsonl" in files, "missing interrupted log")
    known = {"events.jsonl"}
    times = []
    prior = None
    with (folder / "events.jsonl").open("rb") as handle:
        header = handle.readline()
        require(header == line(plan.metadata(f, pin)), "wrong interrupted identity")
        tail = digest(header)

        def take(fields):
            nonlocal tail
            raw = handle.readline()
            if not raw:
                return None
            record = loads(raw)
            require("complete" not in record, "cannot withhold a completed recording")
            names(record, fields + " previous")
            require(
                record.pop("previous") == tail
                and raw == line(dict(record, previous=tail)),
                "interrupted chain",
            )
            tail = digest(raw)
            return record

        def finish():
            require(
                not handle.read(1) and known == files.keys(), "extra partial evidence"
            )
            require(times == sorted(times), "partial time disorder")
            return digest(line(files)), (times[0], times[-1]) if times else None

        for j, event in enumerate(plan.sequence(f)):
            entry = take("index event before")
            if entry is None:
                return finish()
            require(
                type(entry["index"]) is int
                and entry["index"] == j
                and dumps(entry["event"]) == dumps(event),
                "partial schedule",
            )
            before = entry["before"]
            times.append(utc(before[2]))
            trace = tracefile(folder, j)
            if not handle.peek(1) and trace.name not in files:
                return finish()
            prior = environment(before, f, prior)
            is_ref = event[0] in ("before", "after")
            scans = []
            for key, _ in (
                [("trace", None)] if is_ref else capture.template(f["layout"])
            ):
                if key == "trace":
                    if trace.name in files:
                        known.add(trace.name)
                    part = take("trace")
                    if part is None:
                        # The waveform file is created before the chain receives its digest.
                        return finish()
                    require(
                        trace.name in known and files[trace.name] == part["trace"],
                        "partial trace changed",
                    )
                    if not is_ref:
                        scans.append([key, None])
                else:
                    part = take("scan values")
                    if part is None:
                        return finish()
                    require(part["scan"] == key, "partial scan order")
                    scans.append([key, part["values"]])
            stop = take("after isolated")
            if stop is None:
                return finish()
            require(type(stop["isolated"]) is bool, "isolation status")
            times.append(utc(stop["after"][2]))
            try:
                require(stop["isolated"], "failed isolation")
                prior = environment(stop["after"], f, prior)
                capture.measure(f, event, scans)
                protocol.clock(trace, f, event)
            except ValueError:
                # Only the last event may have failed. Its bytes remain committed.
                return finish()
        raise ValueError(
            "cannot withhold a completed recording, even without its footer"
        )


def chronology(blocks, timing):
    windows = defaultdict(list)
    for block in blocks:
        recorded = [timing[k] for k in block["sequence"] if k in timing]
        if not recorded:
            continue
        if len(recorded) == 2:
            require(
                recorded[0][1] < recorded[1][0],
                "wrong assignment order or overlapping runs",
            )
        windows[block["lot"], block["die"]].append((recorded[0][0], recorded[-1][1]))
    for events in windows.values():
        require(
            all(a[1] < b[0] for a, b in pairwise(sorted(events))),
            "interleaved condition runs",
        )


def read_exceptions(root, keys):
    path = root / "exceptions.json"
    if roster.absent(path):
        return {}
    exceptions = loads(roster.regular(path).read_bytes())
    require(
        type(exceptions) is dict and exceptions.keys() <= set(keys),
        "unknown run in exceptions",
    )
    for record in exceptions.values():
        names(record, "kind reason")
        require(
            record["kind"] in ("interrupted", "absent")
            and type(record["reason"]) is str
            and record["reason"].strip()
            and len(record["reason"]) <= 400,
            "explain every lost run",
        )
    return exceptions


def rebuild(root, pin):
    registered, plans = roster.reopen(root, pin)
    exceptions = read_exceptions(root, plans)
    expected = {k for k in plans if exceptions.get(k, {}).get("kind") != "absent"}
    raw = roster.directory(root / "raw")
    require(
        {roster.directory(p).name for p in raw.iterdir()} == expected,
        "missing or hidden attempt",
    )
    timings = {}
    all_runs = {}
    summaries = {}
    committed = set()
    for name, f in sorted(plans.items()):
        row = dict(exceptions.get(name, {"kind": "complete"}))
        all_runs[name] = row
        if row["kind"] == "absent":
            continue
        digest_plan = registered["plans"][name]
        folder = raw / name
        if row["kind"] == "interrupted":
            end, window = interrupted(folder, f, digest_plan)
            if window:
                timings[name] = window
        else:
            result = capture.replay(*roster.paths(root, name), digest_plan, folder)
            end = result["final_digest"]
            timings[name] = (
                utc(result["events"][0]["before"][2]),
                utc(result["events"][-1]["after"][2]),
            )
            summaries[name] = result["summary"]
        require(end not in committed, "reused receipt")
        committed.add(end)
        row["end"] = end
    chronology(registered["blocks"], timings)
    return (
        {
            "schema": "sv-four-outcomes-1",
            "roster": pin,
            "runs": all_runs,
            "origin_verified": False,
            "physical_admission": False,
        },
        registered,
        summaries,
    )


def close(root, pin):
    require(roster.absent(root / "outcomes.json"), "outcomes already present")
    results, _, _ = rebuild(root, pin)
    return roster.write(root / "outcomes.json", results)


def score(root, pin, end):
    from . import decision

    public = roster.pinned(root / "outcomes.json", end)
    current, registered, summaries = rebuild(root, pin)
    require(line(current) == line(public), "changed outcome, explanation or evidence")
    return decision.report(registered, public, end, summaries)
