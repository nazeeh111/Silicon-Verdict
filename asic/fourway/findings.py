"""Score every issued trial, retaining incomplete evidence and missed forecasts."""

import argparse
import gzip
import json
from collections import Counter

from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import chains as c
from . import delivery, queries
from . import stage as s
from . import support as u

ROOT = c.ROOT / "queries"
OUT = ROOT / "outcomes.json.gz"
SUMMARY = ROOT / "summary.json"
CUTOFF = c.SCREEN
DIRECTIONS = ("interval_fs", "strict_fs", "local_fs")
POLICIES = (*u.POLICIES, "draw")
SOURCE = "a452b09359d60c5b914a22c88b8fd2549275e50c"


def classify(margins, field, cutoff=CUTOFF):
    if margins is None:
        return "unresolved"
    selected = [d["first"] for d in margins if d[field] > cutoff]
    require(len(selected) <= 1, "opposing success claims")
    return selected[0] if selected else "no"


def pairs(values, arm, ctl):
    fast, slow = arm
    primary = {}
    summary = {}
    for m in c.PAIRS:
        positions = s.positions(m)
        a = [i for i in c.LANES if s.METHODS[positions[i]] == fast]
        b = [i for i in c.LANES if s.METHODS[positions[i]] == slow]
        points = {}
        for k in CORNERS:
            v = values[m][k]
            p = [v[i][0] for i in a]
            q = [v[i][0] for i in b]
            gaps = [y - x for x, y in zip(p, q, strict=True)]
            points[k] = {
                "local_fs": gaps,
                "worst_fs": max(q) - max(p),
                "clearance_fs": min(*p, *q) - ctl[m][k],
                "forward_fs": min(q) - max(*p, ctl[m][k]),
                "reverse_fs": min(p) - max(*q, ctl[m][k]),
            }
        primary[m] = points

        def best(field, subset=points):
            return min(x[field] for x in subset.values())

        summary[m] = (
            fast
            if best("forward_fs") > CUTOFF
            else slow
            if best("reverse_fs") > CUTOFF
            else "no"
        )
    a, b = (primary[m] for m in c.PAIRS)
    for k in CORNERS:
        x, y = a[k], b[k]
        x0, y0 = x["worst_fs"], y["worst_fs"]
        summary[k] = {
            "worst_flip": x0 * y0 < 0,
            "wide_flip": x0 * y0 < 0 and min(abs(x0), abs(y0)) > CUTOFF,
            "ties": x0 * y0 == 0,
            "local_flips": sum(
                t * r < 0 for t, r in zip(x["local_fs"], y["local_fs"], strict=True)
            ),
        }
    return primary, summary


def evaluate(row, book, data):
    table = {}
    omitted = []
    for m in c.PAIRS:
        table[m] = {k: {} for k in CORNERS}
        for uid in row["links"][m]:
            record = book["paths"][m][uid]
            lane = record["lane"]
            for k, name in record["scripts"].items():
                result = data[m]["answers"][name]
                valid = result["status"] == "exact"
                t = result["period_fs"]
                require(
                    (type(t) is int and t > 0) if valid else t is None,
                    "untrusted period",
                )
                if not valid:
                    omitted.append([m, k, lane, result["status"]])
                table[m][k][lane] = (t, t)
    entry = {k: row[k] for k in ("word", "a", "states", "bit", "known")}
    entry["omitted"] = omitted
    for arm in u.ARMS:
        if any(s.METHODS[s.positions(m)[i]] in arm for m, _, i, _ in omitted):
            entry[arm[0]] = None
            continue
        periods = u.intervals(table, arm, book["controls"])
        points, changes = pairs(table, arm, book["controls"])
        for d, f in zip(periods, ("forward_fs", "reverse_fs"), strict=True):
            # Combined max/min is bounded by each separate interval.
            require(
                all(
                    d["interval_fs"] <= x[f]
                    for group in points.values()
                    for x in group.values()
                ),
                "inconsistent intersection",
            )
        entry[arm[0]] = {"margins": periods, "pairs": points, "changes": changes}
    return entry


def wins(value, field, threshold):
    return classify(value["margins"] if value is not None else None, field, threshold)


def tally(rows, book, arm, cohort):
    a, b = arm
    ids = [i for i, r in enumerate(rows) if cohort == "all" or not r["known"]]
    observed = [rows[i][a] for i in ids]
    valid = [r for r in observed if r is not None]
    outcomes = {}
    for field in DIRECTIONS:
        outcomes[field] = {}
        for cutoff in (0, CUTOFF, 100000, 200000):
            outcomes[field][str(cutoff)] = dict(
                Counter(wins(x, field, cutoff) for x in observed)
            )
    by_bit = {}
    for bit in range(8):
        group = [i for i in ids if rows[i]["bit"] == bit]
        by_bit[str(bit)] = {
            "count": len(group),
            **{
                f: dict(Counter(wins(rows[i][a], f, CUTOFF) for i in group))
                for f in DIRECTIONS
            },
        }
    controls = {}
    for k in CORNERS:
        controls[k] = {
            q: sum(r["changes"][k][q] for r in valid)
            for q in ("ties", "worst_flip", "wide_flip", "local_flips")
        }
    choices = {}
    for key, p in book["nominees"][a][cohort].items():
        idx = p["index"]
        r = rows[idx][a]
        result = r["margins"][p["order"]] if r else None
        require(result is None or p["first"] == result["first"], "direction changed")
        choices[key] = {
            "nominee": p,
            "actual": result,
            "pass": bool(result and result["strict_fs"] > CUTOFF),
        }
    rank = [
        (x["strict_fs"], -i, -d)
        for i in ids
        if rows[i][a] is not None
        for d, x in enumerate(rows[i][a]["margins"])
    ]
    best = None
    if rank:
        value, i, d = max(rank)
        best = {
            "index": -i,
            "order": -d,
            "actual": rows[-i][a]["margins"][-d],
            "word": rows[-i]["word"],
            "bit": rows[-i]["bit"],
        }
        for proposal in choices.values():
            e = proposal["actual"]
            proposal["loss_to_best_margin_fs"] = value - e["strict_fs"] if e else None
    estimators = {}
    for policy in u.POLICIES:
        pairs_of_decisions = Counter()
        for i in ids:
            predicted = classify(book["rows"][i]["estimate"][policy][a], "strict_fs")
            got = wins(rows[i][a], "strict_fs", CUTOFF)
            pairs_of_decisions[predicted + "->" + got] += 1
        estimators[policy] = dict(pairs_of_decisions)
    for totals in outcomes.values():
        for counts in totals.values():
            require(sum(counts.values()) == len(ids), "denominator changed")
    return {
        "cohort": cohort,
        "methods": [a, b],
        "count": len(ids),
        "complete": len(valid),
        "screen": outcomes,
        "by_bit": by_bit,
        "sdf": estimators,
        "changes": controls,
        "layout_only": {
            m: dict(Counter(x["changes"][m] for x in valid)) for m in c.PAIRS
        },
        "nominations": choices,
        "best_retrospective": best,
    }


def calculate(raw=False, fetch=False):
    book = u.read()
    records = {m: queries.audit(m, book, raw, fetch) for m in c.PAIRS}
    for m in c.PAIRS:
        job = queries.ROOT / m / (queries.JOBS[m] + ".json")
        require(
            json.loads(job.read_bytes())["manifest"]["head_sha"] == SOURCE,
            "different trials",
        )
    all_rows = [evaluate(row, book, records) for row in book["rows"]]
    results = {
        k: {a[0]: tally(all_rows, book, a, k) for a in u.ARMS} for k in ("all", "fresh")
    }
    strict = results["all"]["binary"]["screen"]["strict_fs"][str(CUTOFF)]
    zero = not (strict.get("binary") or strict.get("skew"))
    prediction = (
        "unresolved"
        if zero and strict.get("unresolved")
        else ("confirmed" if zero else "rejected")
    )
    return {
        "schema": "sv-common-intervals-1",
        "plan": book["plan"],
        "inputs": u.PIN,
        "jobs": queries.PINS,
        "source": SOURCE,
        "reports": {
            m: {k: r[k] for k in ("gates", "coverage", "max_residual_attoseconds")}
            for m, r in records.items()
        },
        "screen_fs": CUTOFF,
        "evidence": "conditional_asic_simulation",
        "physical": False,
        "approved": False,
        "summary": book["summary"],
        "prediction_zero_binary": prediction,
        "results": results,
        "outcomes_sha256": digest(formatted(all_rows)),
    }, formatted(all_rows)


def run(raw=False, fetch=False, record=False):
    result, rows = calculate(raw, fetch)
    if record:
        with OUT.open("xb") as f:
            f.write(gzip.compress(rows, compresslevel=9, mtime=0))
    require(gzip.decompress(OUT.read_bytes()) == rows, "different outcomes")
    delivery.save(SUMMARY, formatted(result), record)
    for name, r in result["results"]["all"].items():
        print(name, r["count"], r["complete"], r["changes"])
        print(name, "layout", r["layout_only"])
        print(name, "gaps", {k: d[str(CUTOFF)] for k, d in r["screen"].items()})
        print(name, "best", r["best_retrospective"])
    print("Zero Binary/Skew strictly observable", result["prediction_zero_binary"])
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    run(a.raw, a.fetch, a.record)
