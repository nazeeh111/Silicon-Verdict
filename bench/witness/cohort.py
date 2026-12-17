"""Freeze and replay a cohort without admitting any run as physical evidence."""

from collections import Counter, defaultdict

from ..feedback import protocol
from ..fourpair import decision, evidence, roster
from ..fourway import catalog
from ..model import digest, dumps, label, loads, names, require, sha, utc
from ..recording import environment, line, tracefile
from . import capture, plan


def inventory(root, seed):
    items = {}
    pins = {}
    for folder in sorted(roster.directory(roster.directory(root) / "plans").iterdir()):
        key = roster.directory(folder).name
        require(label(key), "invalid key")
        lock, procedure = roster.paths(root, key)
        pin = sha(roster.regular(lock))
        f = plan.resolve(lock, procedure, pin)
        expected = {"plan.json", "procedure.txt"}
        if f["exposure"] is not None:
            expected.add("integration")
            pack = roster.directory(folder / "integration")
            require(
                {p.name for p in pack.iterdir()}
                == {*plan.base.FILES, "predictions.json"},
                "unknown evidence files",
            )
        require(
            {p.name for p in folder.iterdir()} == expected, "unexpected plan member"
        )
        pins[key] = pin
        items[key] = f
    return {
        "schema": "sv-witness-roster-1",
        "policy": plan.POLICY,
        "witness": plan.PIN,
        "authorizes_operation": False,
        "origin_verified": False,
        "plans": pins,
        **roster.arrange(items, seed),
    }, items


def freeze(root, seed):
    require(
        all(
            roster.absent(root / k) for k in ("raw", "exceptions.json", "outcomes.json")
        ),
        "freeze before first exposure",
    )
    data, _ = inventory(root, seed)
    return roster.write(root / "roster.json", data)


def reopen(root, pin):
    known = roster.pinned(root / "roster.json", pin)
    data, items = inventory(root, known["seed"])
    require(line(data) == line(known), "different precommitment")
    return data, items


def recipes(root, pin):
    data, items = reopen(root, pin)
    for block in data["blocks"]:
        for key in block["sequence"]:
            for row in capture.instructions(items[key], data["plans"][key]):
                yield {"run": key, "roster": pin, **row}


def interrupted(folder, f, pin):
    """Keep the exact log prefix. A missing footer cannot hide a complete sweep."""
    hashes = {
        p.name: sha(roster.regular(p)) for p in roster.directory(folder).iterdir()
    }
    known = {"events.jsonl"}
    require(known <= hashes.keys(), "missing event prefix")
    first = last = prior = None
    with (folder / "events.jsonl").open("rb") as handle:
        header = handle.readline()
        require(header == line(plan.metadata(f, pin)), "wrong monitor journal")
        tail = digest(header)

        def read(fields):
            nonlocal tail
            raw = handle.readline()
            if not raw:
                return None
            row = loads(raw)
            require("complete" not in row, "complete run withheld")
            names(row, "previous " + fields)
            require(
                line(row) == raw and row.pop("previous") == tail, "partial log chain"
            )
            tail = digest(raw)
            return row

        def result():
            require(
                known == hashes.keys() and not handle.read(1), "hidden trace or event"
            )
            return digest(line(hashes)), (first, last) if first is not None else None

        for i, event in enumerate(plan.sequence(f)):
            start = read("index event before")
            if start is None:
                return result()
            require(
                type(start["index"]) is int
                and start["index"] == i
                and dumps(start["event"]) == dumps(event),
                "different partial order",
            )
            now = utc(start["before"][2])
            require(last is None or last <= now, "out-of-order attempt")
            last = now
            if first is None:
                first = now
            trace = tracefile(folder, i)
            if not handle.peek(1) and trace.name not in hashes:
                return result()
            prior = environment(start["before"], f, prior)
            scans = []
            ref = event[0] in ("before", "after")
            for tag, _ in [("trace", None)] if ref else capture.template(f["layout"]):
                if tag == "trace":
                    if trace.name in hashes:
                        known.add(trace.name)
                    row = read("trace")
                    if row is None:
                        return result()
                    require(
                        row["trace"] == hashes.get(trace.name) and trace.name in known,
                        "different trace",
                    )
                    if not ref:
                        scans.append([tag, None])
                else:
                    row = read("scan values")
                    if row is None:
                        return result()
                    require(row["scan"] == tag, "invalid scan prefix")
                    scans.append([tag, row["values"]])
            stop = read("after isolated")
            if stop is None:
                return result()
            last = utc(stop["after"][2])
            require(last >= now and type(stop["isolated"]) is bool, "bad stop")
            try:
                require(stop["isolated"], "isolation failed")
                prior = environment(stop["after"], f, prior)
                capture.measure(f, event, scans)
                protocol.clock(trace, f, event)
            except ValueError:
                return result()
        raise ValueError("complete recording marked interrupted")


def read_runs(root, pin):
    registered, plans = reopen(root, pin)
    exceptions = evidence.read_exceptions(root, plans)
    raw = roster.directory(root / "raw")
    expected = {k for k in plans if exceptions.get(k, {}).get("kind") != "absent"}
    require(
        {roster.directory(d).name for d in raw.iterdir()} == expected,
        "unknown or missing attempt",
    )
    timings = {}
    all_runs = {}
    summaries = {}
    ends = set()
    for key, f in sorted(plans.items()):
        folder = raw / key
        detail = dict(exceptions.get(key, {"kind": "complete"}))
        all_runs[key] = detail
        if detail["kind"] == "absent":
            continue
        digest_plan = registered["plans"][key]
        if detail["kind"] == "interrupted":
            end, window = interrupted(folder, f, digest_plan)
            if window:
                timings[key] = window
        else:
            r = capture.replay(*roster.paths(root, key), digest_plan, folder)
            end = r["final_digest"]
            timings[key] = (
                utc(r["events"][0]["before"][2]),
                utc(r["events"][-1]["after"][2]),
            )
            summaries[key] = r["summary"]
        require(end not in ends, "repeated terminal digest")
        ends.add(end)
        detail["end"] = end
    evidence.chronology(registered["blocks"], timings)
    return (
        {
            "schema": "sv-witness-outcomes-1",
            "roster": pin,
            "runs": all_runs,
            "origin_verified": False,
            "physical_admission": False,
        },
        registered,
        summaries,
    )


def close(root, pin):
    require(roster.absent(root / "outcomes.json"), "existing outcomes")
    summary, _, _ = read_runs(root, pin)
    return roster.write(root / "outcomes.json", summary)


def compare(root, pin, end):
    official = roster.pinned(root / "outcomes.json", end)
    actual, data, results = read_runs(root, pin)
    require(line(official) == line(actual), "outcome commitment changed")
    rows = []
    by_condition = defaultdict(list)
    for block in data["blocks"]:
        original, other = [block["runs"][m] for m in catalog.LAYOUTS]
        row = {
            "lab": block["lab"],
            "lot": block["lot"],
            "device": block["die"],
            "condition": block["condition"],
            "runs": [original, other],
            "status": [official["runs"][i]["kind"] for i in (original, other)],
        }
        for endpoint in plan.ENDPOINTS:
            row[endpoint] = (
                decision.evaluate(results[original][endpoint], results[other][endpoint])
                if (original in results and other in results)
                else {"status": "unpaired"}
            )
        by_condition[block["condition"]].append(row)
        rows.append(row)
    groups = {}
    for name, items in sorted(by_condition.items()):
        require(len(items) == data["devices"], "lost enrollment")
        groups[name] = {
            k: decision.summarize([i[k] for i in items]) for k in plan.ENDPOINTS
        }
    return {
        "schema": "sv-witness-score-1",
        "source": data["source"],
        "roster": pin,
        "outcomes": end,
        "layouts": list(catalog.LAYOUTS),
        "devices": data["devices"],
        "observations": results,
        "by_condition": groups,
        "comparisons": rows,
        "policy": plan.POLICY,
        "run_counts": dict(Counter(r["kind"] for r in actual["runs"].values())),
        "physical_admission": False,
        "authorizes_operation": False,
        "eligible_for_training": False,
        "origin_verified": False,
    }
