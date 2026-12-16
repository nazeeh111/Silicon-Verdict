"""Recheck each raw path and the use of SDF endpoints in the two frozen policies."""

import argparse
import gzip
import json
from collections import Counter
from decimal import Decimal

from asic.accumulator.study import unpack
from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import chains, delivery, findings, queries, score, support

FILE = queries.ROOT / "containment.json"


def sides(check, path):
    expected = []
    for net, old, first, last in path["path"]:
        for name in (first, last):
            expected.append((name, net, 1 - old))
    seen = []
    for step in check["source_path"]:
        edge = step["sv_transition"]
        require(edge in ("^", "v", "r", "f", "rise", "fall"), "unknown transition")
        seen.append((step["pin"], step["net"], int(edge in ("^", "r", "rise"))))
    require(
        expected == seen
        and check["startpoint"] == expected[0][0]
        and check["endpoint"] == expected[-1][0]
        and check["type"] == "check",
        "inexact reply pins",
    )


def endpoints(record):
    """Rebuild the SDF envelope independently. All inputs are picoseconds."""
    cap = record["capture_minus_launch_ps"]
    return [
        1000
        * (
            sum(record[name][i] for name in ("cell_ps", "wire_ps", "setup_ps"))
            + 250
            - cap[1 - i]
        )
        for i in range(2)
    ]


def verify(mode, book, fetch=False):
    job = queries.JOBS[mode]
    saved = (queries.ROOT / mode / (job + ".json")).read_bytes()
    require(digest(saved) == queries.PINS[mode], "archive provenance")
    data = archives.raw(json.loads(saved), job, fetch)
    prefix = queries.PREFIX + mode + "-"
    prior = score.evidence(mode)[1]
    previous = {v["script"] for v in prior["answers"]["directed"].values()}
    owners = {}
    for path in book["paths"][mode].values():
        for k, uid in path["scripts"].items():
            owners.setdefault(uid, []).append((k, path))
    require(
        len(owners) == book["summary"]["queries"][mode]
        and not previous.intersection(owners),
        "reused historical command",
    )
    gates = json.loads(data[prefix + "gates.json"])
    queries.batches(book, mode, book_hash(mode), prior=gates)
    require(
        len(gates) == 27
        and all(
            g["mutations"]
            == {
                "bad_data": "direction mismatch snapshot 1",
                "extra_pulse": "sel=0f expected=a3 actual=a7",
            }
            for g in gates
        ),
        "mutation controls",
    )
    checks = json.loads(data[prefix + "result.json"])["answers"]
    require(owners.keys() == checks.keys(), "incomplete coverage")
    observed = set()
    totals = Counter()
    corners = {}
    maximum = None
    counts = 0
    for name, blob in sorted(data.items()):
        if not name.startswith(prefix + "batch-"):
            continue
        answers = unpack(json.loads(blob))
        require(not (set(answers) & observed), "duplicated answer")
        for uid, body in answers.items():
            observed.add(uid)
            (row,) = json.loads(body, parse_float=Decimal)["checks"]
            error, period = score.arithmetic(row, "max")
            fs = 20000000 - round(Decimal(row["slack"]) * 10**15)
            require(
                abs(fs - period) <= 6
                and error <= 5
                and checks[uid]
                == {"reply": digest(body.encode()), "period_fs": fs, "status": "exact"},
                "wrong required time",
            )
            bounds = set()
            for corner, path in owners[uid]:
                sides(row, path)
                counts += 1
                sdf = path["timing"][corner]
                lo, hi = endpoints(sdf)
                require(
                    [lo, hi] == [1000 * n for n in sdf["period_ps"]], "SDF equation"
                )
                bounds.add((corner, lo, hi, path["lane"]))
            require(len(bounds) == 1, "duplicated requests with distinct endpoints")
            k, lo, hi, lane = bounds.pop()
            tag = "above" if fs > hi else "below" if fs < lo else "inside"
            totals[tag] += 1
            corners.setdefault(k, Counter())[tag] += 1
            choice = (fs - hi, uid, k, lane, lo, hi, fs)
            maximum = max(maximum, choice) if maximum else choice
    require(observed == owners.keys(), "unseen answer")
    return {
        "queries": len(observed),
        "checked_routes": counts,
        "overlap": 0,
        "prior": len(previous),
        "mutation_batches": len(gates),
        "counts": dict(totals),
        "corners": {k: dict(v) for k, v in corners.items()},
        "largest_upper_excess": dict(
            zip(
                ["excess_fs", "script", "corner", "lane", "lo_fs", "hi_fs", "fs"],
                maximum,
                strict=True,
            )
        ),
    }


def book_hash(mode):
    return score.read()["layouts"][mode]["net"]


def measures(book):
    raw = gzip.decompress(findings.OUT.read_bytes())
    saved = json.loads(findings.SUMMARY.read_bytes())
    require(
        digest(raw) == saved["outcomes_sha256"] and saved["inputs"] == support.PIN,
        "wrong outcomes",
    )
    observations = json.loads(raw)
    pairs = Counter()
    passed = {k: set() for k, _ in support.ARMS}
    clearances = {k: [] for k in passed}
    for old, actual in zip(book["rows"], observations, strict=True):
        require(
            old["word"] == actual["word"] and old["bit"] == actual["bit"],
            "case ordering",
        )
        for method, included in passed.items():
            forecast = old["estimate"]["endpoint"][method]
            for prior, observed in zip(
                forecast, actual[method]["margins"], strict=True
            ):
                require(prior["first"] == observed["first"], "direction inversion")
                pairs["oriented"] += 1
                for field in ("interval_fs", "strict_fs"):
                    pairs[field + "_overestimated"] += int(
                        prior[field] > observed[field]
                    )
                if observed["interval_fs"] > chains.SCREEN:
                    included.add((old["word"], old["bit"]))
                    clearances[method].append(observed["control_fs"])
    return {
        **pairs,
        "common_passes": len(passed["signed"] & passed["binary"]),
        "best_control_fs": {k: max(v) for k, v in clearances.items()},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    book = support.read()
    results = {k: verify(k, book, a.fetch) for k in chains.PAIRS}
    findings_table = measures(book)
    print(results, findings_table)
    delivery.save(
        FILE,
        formatted(
            {
                "layouts": results,
                "margins": findings_table,
                "physical": False,
                "approved": False,
                "evidence": "replay_of_asic_estimates",
            }
        ),
        a.record,
    )


if __name__ == "__main__":
    main()
