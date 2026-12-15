"""Admit all registered blocks exactly once. Never infer the physical origin."""

import itertools
import re
from collections import Counter, defaultdict

from ..feedback import protocol
from ..mixed import plan, reader
from ..model import digest, dumps, loads, names, require, sha, utc
from ..recording import environment, line, tracefile
from . import analysis, roster

SCHEMA = "sv-crossover-outcomes-1"


def partial(folder, f, pin):
    """Bind a stopped run to this exact plan. No interruption counts as a pass."""
    require(folder.is_dir() and not folder.is_symlink(), "missing partial run")
    files = {x.name: sha(roster.regular(x)) for x in folder.iterdir()}
    require("events.jsonl" in files, "missing partial log")
    expected = {"events.jsonl"}
    times = []
    prior = None
    previous = None
    with (folder / "events.jsonl").open("rb") as stream:
        header = stream.readline()
        require(header == line(plan.metadata(f, pin)), "partial header")
        tail = digest(header)

        def take(fields):
            nonlocal tail
            raw = stream.readline()
            if not raw:
                return None
            entry = loads(raw)
            require("complete" not in entry, "completed run withheld")
            names(entry, fields + " previous")
            require(
                entry.pop("previous") == tail
                and line(dict(entry, previous=tail)) == raw,
                "partial chain",
            )
            tail = digest(raw)
            return entry

        for j, event in enumerate(plan.sequence(f)):
            start = take("index event before")
            if start is None:
                break
            if previous is not None:
                # The recorder will not emit a later event unless every check
                # on its predecessor succeeded. Retain a failed *last* event.
                stop, scans, last, trace = previous
                require(stop["isolated"] is True, "continued after failed isolation")
                prior = environment(stop["after"], f, prior)
                reader.measure(f, last, scans)
                protocol.clock(trace, f, last)
            require(
                type(start["index"]) is int
                and start["index"] == j
                and dumps(start["event"]) == dumps(event),
                "partial schedule",
            )
            times.append(utc(start["before"][2]))
            reference = event[0] in ("before", "after")
            # A failed initial environment check leaves exactly the start record.
            if stream.peek(1) or tracefile(folder, j).name in files:
                prior = environment(start["before"], f, prior)
            scans = []
            for key, _ in (
                [("trace", None)] if reference else reader.template(f["layout"])
            ):
                if key == "trace":
                    path = tracefile(folder, j).name
                    data = take("trace")
                    # The writer persists the trace before recording its hash.
                    if path in files:
                        expected.add(path)
                    if data is None:
                        break
                    require(
                        path in files and data["trace"] == files[path], "partial trace"
                    )
                    if not reference:
                        scans.append(["trace", None])
                else:
                    data = take("scan values")
                    if data is None:
                        break
                    require(data["scan"] == key, "partial scan order")
                    scans.append([key, data["values"]])
            else:
                stop = take("after isolated")
                if stop is not None:
                    times.append(utc(stop["after"][2]))
                    require(type(stop["isolated"]) is bool, "isolation record")
                    previous = (stop, scans, event, tracefile(folder, j))
                    continue
            break
        else:
            # All planned records are present. A missing footer is not enough
            # to hide an otherwise valid sweep. A failed guard can occur last.
            require(not stream.read(1), "completed run withheld or extra bytes")
            stop, scans, last, trace = previous
            require(last[0] == "after" and scans == [], "missing final reference")
            if stop["isolated"]:
                try:
                    environment(stop["after"], f, prior)
                    protocol.clock(trace, f, last)
                except ValueError:
                    # The last reference or operating condition itself failed.
                    pass
                else:
                    raise ValueError("complete replayable recording without footer")
        require(not stream.read(1), "extra bytes")
    require(files.keys() == expected, "extra partial evidence")
    require(times == sorted(times), "partial time disorder")
    return digest(line(files)), (times[0], times[-1]) if times else None


def check_times(blocks, periods):
    """One physical die cannot participate twice during the same time window."""
    intervals = defaultdict(list)
    for block in blocks:
        a, b = block["sequence"]
        if a in periods and b in periods:
            require(periods[a][1] < periods[b][0], "layout order or separation")
        spans = [periods[k] for k in (a, b) if k in periods]
        if spans:
            intervals[block["lot"], block["die"]].append((spans[0][0], spans[-1][1]))
    for windows in intervals.values():
        ordered = sorted(windows)
        require(
            all(x[1] < y[0] for x, y in itertools.pairwise(ordered)),
            "overlapping or interleaved blocks on one die",
        )


def score(root, registered, published):
    data, plans = roster.reopen(root, registered)
    raw = roster.regular(root / "outcomes.json").read_bytes()
    require(digest(raw) == published, "wrong outcomes digest")
    outcomes = loads(raw)
    names(outcomes, "schema roster results")
    results = outcomes["results"]
    require(
        outcomes["schema"] == SCHEMA
        and outcomes["roster"] == registered
        and type(results) is dict
        and results.keys() == plans.keys(),
        "missing or extra run",
    )
    rawdir = root / "raw"
    expected = {k for k, v in results.items() if v["kind"] != "absent"}
    require(
        rawdir.is_dir()
        and not rawdir.is_symlink()
        and {d.name for d in rawdir.iterdir()} == expected,
        "hidden or unlisted recording",
    )
    periods = {}
    records = {}
    seen = set()
    for key, entry in sorted(results.items()):
        kind = entry["kind"]
        require(kind in ("complete", "absent", "interrupted"), "invalid status")
        if kind != "complete":
            names(entry, "kind reason" + (" end" if kind == "interrupted" else ""))
            require(
                type(entry["reason"]) is str and entry["reason"].strip(),
                "explain missing evidence",
            )
        records[key] = entry
        if kind == "absent":
            continue
        end = entry["end"]
        require(
            type(end) is str and re.fullmatch("[0-9a-f]{64}", end) and end not in seen,
            "invalid or duplicate final digest",
        )
        seen.add(end)
        folder = rawdir / key
        pin = data["plans"][key]
        if kind == "interrupted":
            identity, times = partial(folder, plans[key], pin)
            require(identity == end, "changed partial evidence")
            if times:
                periods[key] = times
        else:
            names(entry, "kind end")
            run = reader.replay(*roster.paths(root, key), pin, folder, end)
            periods[key] = (
                utc(run["events"][0]["before"][2]),
                utc(run["events"][-1]["after"][2]),
            )
            records[key] = dict(entry, data=run)
    check_times(data["blocks"], periods)
    rows = [
        row
        for block in data["blocks"]
        for row in analysis.compare(block, plans, records)
    ]
    estimands, contrasts = analysis.aggregate(rows)
    return {
        "schema": "sv-crossover-score-1",
        "source": data["source"],
        "origin_verified": False,
        "eligible_for_training": False,
        "authorizes_operation": False,
        "roster": registered,
        "outcomes": published,
        "devices": data["devices"],
        "blocks": len(data["blocks"]),
        "runs": dict(Counter(v["kind"] for v in results.values())),
        "rows": rows,
        "by_condition": estimands,
        "across_conditions": contrasts,
        "paired_assignment_changes": analysis.interaction(rows),
    }
