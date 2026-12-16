"""Keep the second executions separate. Compare field values without pooling."""

import argparse
import json
import re
from collections import Counter

import recovery as r

# isort: split
from asic.recurrence import archives

REVISION = "cf29318f84a1eb77f5c043712f45d562d4ddea8c"
REPEATS = {
    "base-left": 49825958734,
    "base-right": 49825972537,
    "names-left": 49825984921,
    "names-right": 49826016999,
    "order-left": 49826049638,
    "order-right": 49826065720,
    "both-left": 49826077214,
    "both-right": 49826086261,
}
OUT = r.f.DATA / "repeats"
require = r.require
f = r.f
PREFIX = r.evidence.PREFIX
EVIDENCE = {
    "physical": False,
    "approved": False,
    "diagnostic_only": True,
    "official": "withheld",
    "kind": "independent_tool_repeat",
    "revision": REVISION,
}


def targets(stage):
    return OUT / (stage + "-receipt.json"), OUT / (stage + ".json")


def check_receipt(stage, meta, jobs):
    m = archives.check(meta, "presentation-" + stage)
    require(
        m["head_sha"] == REVISION
        and str(REPEATS[stage]) == meta["pin"]["run"]
        and m["html_url"] == r.ORIGIN + str(REPEATS[stage])
        and m["artifacts"][0]["selected"] == len(m["files"]) == 161
        and set(m["files"])
        == {PREFIX + r.run.job_name(j) + ".json" for j in jobs}
        | {PREFIX + "panel.json"}
        and f.sha(f.encoded(m)) == meta["pin"]["manifest_sha256"],
        "repeat manifest",
    )
    return m["files"]


def check_stage(stage, jobs, pre, fetch=False, raw=False, retain=None):
    rec, tab = targets(stage)
    label = "presentation-" + stage
    if retain:
        require(
            re.fullmatch(r"[0-9a-f]{40}", retain) and not raw and not fetch,
            "issue one receipt at a time",
        )
        meta, files = archives.seal(str(REPEATS[stage]), retain, label)
        blob = files[PREFIX + "panel.json"]
    else:
        meta = json.loads(rec.read_bytes())
        files = archives.raw(meta, label, fetch) if raw or fetch else None
        blob = tab.read_bytes()
    sources = check_receipt(stage, meta, jobs)
    require(f.sha(blob) == sources[PREFIX + "panel.json"], "different full panel")
    doc = json.loads(blob)
    obs = doc["observations"]
    require(
        doc["phase"] == stage
        and doc["tools"] == pre["tools"]
        and doc["source"] == f.hashfile(f.BOOK)
        and doc["evidence"] == "modeled_asic"
        and doc["physical"] is doc["approved"] is False
        and doc["before"] == r.route_lock.FORECAST
        and set(obs) == set(pre["observations"]),
        "source of repeat",
    )
    with r.reader():
        for job in jobs:
            key = r.run.job_name(job)
            row = obs[key]
            prior = pre["observations"][key]
            path = PREFIX + key + ".json"
            require(row["snapshot"] == sources[path], "unbound raw record")
            if "failure" not in row:
                require(
                    row["presentation"] == prior["identities"][stage.split("-")[0]]
                    and r.run.judgment.qualify(row["routed"]) == row["issues"],
                    "unqualified repeat",
                )
            else:
                require(
                    row["failure"] and set(row) == {"failure", "snapshot"},
                    "unreported failure",
                )
            if files is not None and not retain:
                decoded = r.run.decode(job, stage, files[path], prior)
                require(f.encoded(decoded) == f.encoded(row), "repeat summary mismatch")
    if retain:
        r.publish(rec, f.encoded(meta), True)
        r.publish(tab, blob, True)
    print(
        stage,
        len(obs),
        "jobs",
        "raw replay" if files is not None and not retain else "verified table",
        flush=True,
    )
    return obs


def changed(before, after, at=""):
    """Treat an added or deleted field, list item or changed scalar as one change."""
    if type(before) is not type(after):
        return [at]
    if isinstance(before, dict):
        keys = sorted(before.keys() | after.keys())
    elif isinstance(before, list):
        keys = range(max(len(before), len(after)))
        before = dict(enumerate(before))
        after = dict(enumerate(after))
    else:
        return [] if before == after else [at]
    result = []
    for k in keys:
        child = at + "/" + str(k)
        if k in before and k in after:
            result.extend(changed(before[k], after[k], child))
        else:
            result.append(child)
    return result


def compare(before, after):
    require(set(before) == set(after) and len(before) > 0, "unmatched comparison")
    differences = {}
    incomplete = []
    diagnostics = {}
    changed_flags = []
    shifts = {corner: [] for corner in ("tt", "ff", "ss")}
    same_blob = 0
    field_count = Counter()
    for k, row in before.items():
        second = after[k]
        same_blob += int(row["snapshot"] == second["snapshot"])
        first, other = (
            {key: x for key, x in d.items() if key != "snapshot"} for d in (row, second)
        )
        if "failure" in first or "failure" in other:
            incomplete.append(k)
            continue
        delta = changed(first, other)
        if delta:
            field_count.update(delta)
            differences[k] = delta
        if bool(first["issues"]) != bool(other["issues"]):
            changed_flags.append(k)
        for corner, differences_for_corner in shifts.items():
            a, b = (d["routed"]["views"][corner]["period_fs"] for d in (first, other))
            differences_for_corner.append(b - a)
            if a != b:
                diagnostics[k + "/" + corner] = [a, b]
    return {
        "attempts": len(before),
        "matched": len(before) - len(incomplete),
        "equal_envelopes": same_blob,
        "missing": incomplete,
        "eligibility_changes": changed_flags,
        "different_fields": dict(field_count),
        "different_rows": differences,
        "different_periods": diagnostics,
        "max_absolute_period_difference_fs": {
            c: max(map(abs, ds), default=None) for c, ds in shifts.items()
        },
        "exact_parsed_match": not incomplete and not differences,
    }


def comparison_summary(observations):
    stats = {}
    digests = {}
    for k in r.STAGES:
        first = json.loads(r.paths(k)[1].read_bytes())
        require(
            first["diagnostic_only"] is True and first["official"] == "withheld",
            "bad class",
        )
        stats[k] = compare(first["observations"], observations[k])
        digests[k] = {path.name: f.hashfile(path) for path in targets(k)}
    fields = ("attempts", "matched", "equal_envelopes")
    missing = any(v["missing"] for v in stats.values())
    maxima = (
        None
        if missing
        else {
            c: max(v["max_absolute_period_difference_fs"][c] for v in stats.values())
            for c in ("tt", "ff", "ss")
        }
    )
    return {
        **EVIDENCE,
        "attempts_sha256": r.FAILURES,
        "original_index_sha256": f.hashfile(r.OUT / "evidence.json"),
        "trials": digests,
        "phase": stats,
        "totals": {
            **{k: sum(v[k] for v in stats.values()) for k in fields},
            "changed_rows": sum(len(v["different_rows"]) for v in stats.values()),
            "changed_fields": sum(
                sum(v["different_fields"].values()) for v in stats.values()
            ),
            "eligibility_changes": sum(
                len(v["eligibility_changes"]) for v in stats.values()
            ),
            "max_absolute_period_difference_fs": maxima,
            "exact_parsed_match": all(v["exact_parsed_match"] for v in stats.values()),
        },
    }


def main(args):
    r.attempts()
    book = f.read()
    pre = r.run.verify(book)
    observed = {}
    phases = r.STAGES if args.stage == "all" else (args.stage,)
    with r.run.register(book) as jobs:
        for k in phases:
            observed[k] = check_stage(k, jobs, pre, args.fetch, args.raw, args.retain)
    if args.stage == "all":
        require(
            json.loads((r.OUT / "evidence.json").read_bytes()) == r.index(),
            "stale first observations",
        )
        report = comparison_summary(observed)
        r.publish(OUT / "comparison.json", f.encoded(report), args.issue)
        print(report["totals"])
        print(
            "Matched computational repeats only. Original failure and submission hold retained."
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", nargs="?", choices=("all", *r.STAGES), default="all")
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--fetch", action="store_true")
    group.add_argument("--raw", action="store_true")
    group.add_argument("--retain", metavar="PUBLIC_COMMIT")
    cli.add_argument("--issue", action="store_true")
    args = cli.parse_args()
    require(not args.retain or args.stage != "all", "one stage per receipt")
    require(not args.issue or args.stage == "all", "issue only complete comparisons")
    main(args)
