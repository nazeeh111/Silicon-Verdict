"""Independent reader for all 192 job histories, using exact rational period comparisons."""

import hashlib
import itertools
import json
import zlib
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
M = ("Direct", "Fold", "Delta", "Butterfly")
S = (17, 53, 97)
POLICIES = (
    "direct",
    "fold",
    "lut",
    "depth",
    "residual",
    "residual_seed",
    "racing",
    "fixed",
)
PLAN = "ed4184e0808629156d804e8e7c801400c5e76be4"
FORECAST = "5aa67661ea35e3a24416f3e0e023ff112d8ed422"
ORDERS = "ed4385a03ddfff1e06aa920749fea8e41e44bf5e047a13e28191ed2b2deefe0f"


def need(test, message):
    if not test:
        raise ValueError(message)


def pairs(values):
    out = dict(values)
    need(len(out) == len(values), "duplicate field")
    return out


def same(a, b):
    need(
        json.dumps(a, sort_keys=True, allow_nan=False)
        == json.dumps(b, sort_keys=True, allow_nan=False),
        "receipt mismatch",
    )


def sha(v):
    return hashlib.sha256(v).hexdigest()


def read(name, base=HERE):
    data = (base / name).read_bytes()
    if name.endswith(".z"):
        z = zlib.decompressobj()
        data = z.decompress(data, 20_000_000)
        need(z.eof and not z.unused_data, "compressed data")
    return json.loads(data, object_pairs_hook=pairs)


def period(text):
    record = json.loads(text, parse_float=Q, object_pairs_hook=pairs)
    (clk,) = record["fmax"]
    f = record["fmax"][clk]
    need(f["constraint"] == 12 and f["achieved"] > 0, "report frequency")
    result = Q(10**6) / f["achieved"]
    chains = [
        x["path"]
        for x in record["critical_paths"]
        if x["to"] == x["from"] == "posedge " + clk
    ]
    (chain,) = chains
    need(
        chain[0]["type"] == "clk-to-q" and chain[-1]["type"] == "setup",
        "not a clocked path",
    )
    need(all(seg["delay"] >= 0 for seg in chain), "negative delay")
    need(abs(sum(Q(seg["delay"]) for seg in chain) * 1000 - result) < 1, "path sum")
    return result, chain[0]["from"]["cell"], chain[-1]["to"]["cell"]


def inspect(record):
    raw = record["text"].encode("ascii")
    need(
        sha(raw) == record["sha256"]
        and not any(x in raw for x in (b"/Users/", b"/private/", b"/home/")),
        "report provenance",
    )
    p, a, b = period(record["text"])
    same([str(p), a, b], [record["period"], record["start"], record["end"]])
    need(type(record["elapsed_ms"]) is int and record["elapsed_ms"] >= 0, "runtime")
    return p


def safe(data, name, limit):
    # Independent rectangular certificate. The winner must be exhausted
    # and have a sufficiently high lower bound for every other option.
    known = data[name]
    if set(known) != set(S):
        return False
    upper = max(known.values())
    return all(
        any(v * (10**6 + limit) >= 10**6 * upper for v in data[m].values()) for m in M
    )


def decision(data, name, rule, threshold, settings, seed_order):
    first = next((m for m in M if safe(data, m, threshold)), None)
    done = [m for m in M if len(data[m]) == 3]
    best = min((max(data[m].values()) for m in done), default=None)
    if rule == "racing":
        if first is not None:
            return min(done, key=lambda m: (max(data[m].values()), M.index(m)))
        option = min(
            (m for m in M if m not in done),
            key=lambda m: (max(data[m].values(), default=0), M.index(m)),
        )
        return option, next(k for k in S if k not in data[option])
    priority = settings[name]["order"]["direct" if rule == "fixed" else rule]
    for design in priority:
        if design in done:
            continue
        lower = max(data[design].values(), default=0)
        if (
            rule != "fixed"
            and best is not None
            and lower * (10**6 + threshold) >= best * 10**6
        ):
            continue
        if rule != "fixed" and data[design]:
            # A completed incumbent may have improved after this option was abandoned.
            need(
                lower * (10**6 + threshold) < best * 10**6
                if best is not None
                else True,
                "expired option",
            )
        schedule = seed_order[design] if rule == "residual_seed" else S
        return design, next(k for k in schedule if k not in data[design])
    return min(done, key=lambda m: (max(data[m].values()), priority.index(m)))


def verify_path(doc, orders, table):
    task, rule, target = doc["task"], doc["policy"], doc["limit_ppm"]
    need(rule in POLICIES and type(target) is int and target in (0, 20100), "policy")
    state = {m: {} for m in M}

    def ask():
        return decision(
            state, task, rule, target, orders["panels"], orders["seed_order"]
        )

    for m, s, v in doc["transcript"]:
        need(
            ask() == (m, s) and s not in state[m] and type(s) is int, "unauthorized job"
        )
        need(Q(v) > 0 and str(table[task][m][s]) == v, "response")
        state[m][s] = Q(v)
    winner = ask()
    need(
        winner == doc["selected"] and safe(state, winner, target),
        "unsupported stopping rule",
    )
    costs = {m: max(v.values()) for m, v in table[task].items()}
    best = min(costs.values())
    start = doc["transcript"][0][0]
    delta = costs[winner] / best - 1
    need(10**6 * delta <= target, "choice violated target")
    count = len(doc["transcript"])
    same(
        doc,
        {
            "task": task,
            "policy": rule,
            "limit_ppm": target,
            "transcript": doc["transcript"],
            "selected": winner,
            "first_choice": start,
            "first_excess": str(costs[start] / best - 1),
            "achieved_excess": str(delta),
            "hindsight_gap": count - 6,
        },
    )
    # Show tightness of the six-job comparator on the complete data.
    witness = {
        m: ({**v} if m == winner else {max(v, key=v.get): max(v.values())})
        for m, v in state.items()
    }
    need(
        safe(witness, winner, target) and sum(map(len, witness.values())) == 6,
        "incomplete minimal witness",
    )
    # Any one of the six deletions must destroy this claim.
    for m in M:
        for s in list(witness[m]):
            value = witness[m].pop(s)
            need(not safe(witness, winner, target), "deletion did not invalidate")
            witness[m][s] = value
    return count


def comparisons(panel, measures, values):
    votes = {}
    for metric in ("lut", "carry", "depth"):
        result = {"agreement": 0, "reversal": 0, "tie": 0}
        for task in panel:
            for m, n in itertools.combinations(M, 2):
                a, b = measures[task][m][metric], measures[task][n][metric]
                x, y = max(values[task][m].values()), max(values[task][n].values())
                verdict = (
                    "tie"
                    if a == b or x == y
                    else ("agreement" if (a < b) == (x < y) else "reversal")
                )
                result[verdict] += 1
        votes[metric] = result
    return votes


def recount(labels, rows, measurements, table):
    result = {"proxies": comparisons(labels, measurements, table)}
    for budget in (0, 20100):
        details = {}
        size = len(labels)
        lengths = {
            k: [len(rows[(label, k, budget)]["transcript"]) for label in labels]
            for k in POLICIES
        }
        for k, counts in lengths.items():
            total = sum(counts)
            entry = {
                "tasks": size,
                "jobs": total,
                "gap_to_hindsight": total - size * 6,
                "fewest_jobs": min(counts),
                "most_jobs": max(counts),
                "jobs_histogram": {str(j): n for j, n in Counter(counts).items()},
            }
            for field in ("first_excess", "achieved_excess"):
                scores = [Q(rows[t, k, budget][field]) for t in labels]
                entry[field] = {
                    "positive": len(scores) - scores.count(0),
                    "mean_ppb": round(sum(scores) * 1000000000 / size),
                    "max_ppb": round(max(scores) * 10**9),
                }
            if k in ("residual_seed", "residual"):
                differences = {}
                for base in POLICIES:
                    if base == k:
                        continue
                    hist = [counts[i] - lengths[base][i] for i in range(size)]
                    cuts = [
                        Q(sum(hist[:i] + hist[i + 1 :]), size - 1) for i in range(size)
                    ]
                    differences[base] = {
                        "jobs_difference": total - sum(lengths[base]),
                        "same": hist.count(0),
                        "fewer": sum(x < 0 for x in hist),
                        "more": sum(x > 0 for x in hist),
                        "leave_one_out_means": list(map(str, cuts)),
                        "leave_one_out_range": [str(min(cuts)), str(max(cuts))],
                    }
                entry["minus"] = differences
            details[k] = entry
        result[str(budget)] = details
    return result


def replay():
    need(sha((HERE / "orders.json").read_bytes()) == ORDERS, "changed orders")
    orders = read("orders.json")
    observations = read("held.json.z")
    records = read("paths.json.z")
    report = read("results.json")
    labels = orders["split"]["reference"] + orders["split"]["challenge"]
    need(
        len(labels) == len(set(labels)) == 12 and len(observations) == 144,
        "number of tasks",
    )
    table = {}
    for t in labels:
        table[t] = {}
        for m in M:
            item = table[t][m] = {}
            for s in S:
                r = observations[f"{t}-{m}-{s}"]
                need(
                    r["map_sha256"] == orders["map"][t][m]["map_sha256"], "map binding"
                )
                item[s] = inspect(r)
    paths = {(q["task"], q["policy"], q["limit_ppm"]): q for q in records}
    need(len(paths) == len(records) == 192, "history count")
    for doc in records:
        verify_path(doc, orders, table)
    panel = {
        k: recount(orders["split"][k], paths, orders["map"], table)
        for k in ("reference", "challenge")
    }
    same(
        report,
        {
            "plan": PLAN,
            "forecast": FORECAST,
            "forecast_sha256": ORDERS,
            "held_reports_sha256": sha((HERE / "held.json.z").read_bytes()),
            "query_paths_sha256": sha(
                zlib.decompress((HERE / "paths.json.z").read_bytes())
            ),
            "timing_source": "nextpnr-ice40 UP5K SG48 timing estimates",
            "holdout_routes_run": 144,
            "all_launch_names_samples": all(
                x["start"].startswith("samples_") for x in observations.values()
            ),
            "holdout_sum_tool_ms": sum(x["elapsed_ms"] for x in observations.values()),
            "device_measurements": 0,
            "counts_are_counterfactual": True,
            "panels": panel,
        },
    )
    print(
        "Verified 144 reports, 192 adaptive and fixed transcripts, 1,152 pivotal deletions and both outcome tables."
    )


if __name__ == "__main__":
    replay()
