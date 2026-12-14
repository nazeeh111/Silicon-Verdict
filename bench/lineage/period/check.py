"""Audit every score, the lexicographic sample and directed STA records offline."""

import argparse
import gzip
import json
import random
from collections import Counter, defaultdict
from decimal import Decimal

from manufacturing import monitor
from manufacturing.records import digest, formatted, require

from .. import receipts
from . import backwards, replay
from . import model as m


def margins(t, limit, which):
    """Compare endpoints by all combinations across and within replicas."""
    fast, slow = ((0, 1), (2, 3)) if which == "direct" else ((2, 3), (0, 1))
    h = w = p = 20_000_000
    for c in ("ss", "tt", "ff"):
        b = t[c]
        h = min(h, *(lower - limit[c] for lower, upper in b))
        for i in fast:
            for j in slow:
                gap = b[j][0] - b[i][1]
                w = min(w, gap)
                if i % 2 == j % 2:
                    p = min(p, gap)
    return {
        "common": min(w, h),
        "matched": min(p, h),
        "ignoring": w,
        "control": h,
        "separation": w,
        "paired": p,
    }


def distinct_order(t, c, which):
    return margins(t, c, which)["common"] > 50_000


def check_record(r, limits):
    data, direction = r["period_fs"], r["order"]
    expected = margins(data, limits, direction)
    require(r["gaps_fs"] == expected, "separation mismatch")
    for width in (0, 25, 50):
        span = r["intervals"][str(width)]
        good = expected["common"] > width * 2000
        require((span is not None) == good, "period opening mismatch")
        if not good:
            continue
        require(span.keys() == limits.keys(), "dropped opening")
        for k, z in span.items():
            low, high = z["lower_fs"], z["upper_fs"]
            h = width * 1000
            require(
                low >= limits[k] + h
                and low < high
                and low + high == z["midpoint_twice_fs"]
                and high - low == z["half_width_twice_fs"],
                "incorrect clock setting",
            )
            f, s = (0, 2) if direction == "direct" else (2, 0)
            require(
                low - h == max(limits[k], *(q[1] for q in data[k][f : f + 2]))
                and high + h == min(q[0] for q in data[k][s : s + 2]),
                "wrong endpoint",
            )
    return expected


def choose(data, limits, baseline, selection, seed, task):
    masks = [int(v, 16) for v in data["masks"]]
    require(
        len(masks) == 128 and all(v.bit_length() <= 65536 for v in masks),
        "mask dimensions",
    )
    n = sum(v.bit_count() for v in masks)
    require(
        n == baseline["count"] and seed == selection["seed"], "different population"
    )
    # Reverse enumeration uses the original arithmetic over all words.
    changes = 0
    for answer in backwards.expected(task):
        for j in range(16):
            step = 1 << j
            z = backwards.population(j).before
            paired = ((answer & z) >> step) | ((answer & ~z) << step)
            changes += (answer ^ paired).bit_count()
    counts = Counter(changing=changes, eligible=n, classes=len(data["rows"]))
    assignments = Counter()
    best = {}
    candidates = defaultdict(list)
    hashes = []
    for out, bit, word, size, mask_hash, bounds in data["rows"]:
        require(
            0 <= out < 8
            and 0 <= bit < 16
            and 0 <= word < 65536
            and size > 0
            and masks[16 * out + bit] & (1 << word),
            "out-of-frame witness",
        )
        hashes.append((out, bit, word, size, mask_hash))
        candidates[out, bit].append(bounds)
        assignments[16 * out + bit] += size
        for i, direction in enumerate(("direct", "alternative")):
            values = margins(bounds, limits, direction)
            for policy in ("common", "matched", "ignoring"):
                if values[policy] > 50_000:
                    counts[policy + "_" + direction] += size
                order = (-values[policy], i, out, bit, word)
                if policy not in best or order < best[policy][0]:
                    best[policy] = order, bounds
    require(
        len(hashes) == baseline["classes"]
        and digest(repr(sorted(hashes)).encode()) == baseline["inventory"]
        and all(assignments[i] == v.bit_count() for i, v in enumerate(masks))
        and dict(counts) == selection["counts"],
        "incorrect population",
    )
    if not n:
        require(
            not selection["chosen"] and selection["draw"] is None, "false eligibility"
        )
        return
    rank = random.Random(seed).randrange(n)
    require(rank == selection["draw"], "wrong uniform rank")
    require(set(selection["chosen"]) == set(m.POLICIES), "incomplete choices")
    for key, choice in selection["chosen"].items():
        out, bit, w = choice["output"], choice["flipped"], choice["initial"]
        pred = choice["prediction"]
        t = pred["period_fs"]
        z = check_record(pred, limits)
        direction = pred["order"]
        if key == "uniform":
            # Convert the selected word back to its cumulative rank.
            idx = out * 16 + bit
            place = (
                sum(v.bit_count() for v in masks[:idx])
                + (masks[idx] % 2**w).bit_count()
            )
            require(
                place == rank
                and masks[idx] & (1 << w)
                and t in candidates[out, bit]
                and direction
                == max(m.ORDERS, key=lambda d: margins(t, limits, d)["common"]),
                "not the sampled word",
            )
        else:
            require(
                best[key] == ((-z[key], m.ORDERS.index(direction), out, bit, w), t),
                "nonoptimal input",
            )
        for c in m.CORNERS:
            require(
                t[c]
                == [
                    [1000 * x for x in v["timing"][c]["period_ps"]]
                    for v in choice["paths"]
                ],
                "different time bounds",
            )


def population():
    plans, census = replay.lock()
    data = monitor.validated()
    active = set()
    totals = Counter()
    for j, (name, tasks) in enumerate(m.LAYOUTS.items()):
        planset = plans[name]
        ref = data[name]
        require(
            planset["gds_sha256"] == ref["gds_sha256"]
            and planset["netlist_sha256"] == ref["netlist_sha256"],
            "different inputs",
        )
        c = {
            z: int(Decimal(str(t["held"]["control_ps"])) * 1000)
            for z, t in ref["timing"].items()
        }
        require(planset["controls_fs"] == c, "different reference periods")
        prior = json.loads((m.ROOT / (name + "-logic.json")).read_bytes())
        for i, task in enumerate(tasks):
            first = 2 + 6 * i
            for k, arm in enumerate(m.ARMS):
                label = task + "_" + arm
                r = planset["comparisons"][label]
                require(
                    r["lanes"] == [first, first + 5, first + k + 1, first + 4 - k],
                    "wrong copies",
                )
                choose(
                    census[label], c, prior[label], r, 774020 + 4 * j + 2 * i + k, task
                )
                active.add(label)
                totals.update(r["counts"])
        require(set(prior) == set(planset["comparisons"]), "wrong contrast inventory")
    require(active == census.keys() and len(active) == 8, "unexpected contrast")
    print("Reviewed", len(active), "sets.", dict(totals))
    return plans


def retime(raw, desc):
    rows = json.loads(raw, parse_float=Decimal)["checks"]
    if not rows:
        return {"status": "missing"}
    (item,) = rows
    wanted = [
        (pin, "v" if sign else "^")
        for wire, sign, p, q in desc["path"]
        for pin in (p, q)
    ]
    actual = [(p["pin"], p["sv_transition"]) for p in item["source_path"]]
    require(
        item["type"] == "check"
        and item["path_type"] == "max"
        and item["source_clock"] == item["target_clock"] == "clk"
        and item["source_clock_edge"] == item["target_clock_edge"] == "rise",
        "invalid setup measurement",
    )
    if (
        actual != wanted
        or item["startpoint"] != desc["launch_q"]
        or item["endpoint"] != desc["capture_d"]
    ):
        return {
            "status": "divergent",
            "returned": [[p, {"^": "0", "v": "1"}[v]] for p, v in actual],
        }
    value = 20_000_000 - Decimal(item["slack"]) * 10**15
    require(value.is_finite() and 0 < value < 20_000_000, "out of range")
    return {"status": "exact", "required_fs": int(value.to_integral_value())}


def audit_paths(plan, receipts_by_key, layout):
    key = layout + "-periods.json"
    d = receipts.read(receipts_by_key, m.ROOT / key, key)
    raw_name = layout + "-paths.json"
    with gzip.open(m.ROOT / (raw_name + ".gz"), "rb") as stream:
        raw = stream.read(12_000_000)
    require(digest(raw) == receipts_by_key.pop("audit/" + raw_name), "report bytes")
    reports = json.loads(raw)
    scenes, links, queries = replay.requests(plan)
    require(
        d["predictions"] == replay.PREDICTIONS
        and d["physical"] is d["submitted"] is False
        and d["layout"] == layout
        and d["assignments"] == links
        and queries.keys() == reports.keys() == d["measurements"].keys(),
        "unmatched requests",
    )
    logic = d["simulation"]
    require(
        logic["vectors"] == len(scenes)
        and logic["claims"] == sum(map(len, scenes.values()))
        and logic["deliberate_polarity_fault"] == "detected"
        and logic["netlist_sha256"] == plan["netlist_sha256"]
        and logic["value_checks"] == 48 * len(scenes),
        "wrong gate evidence",
    )
    for k, (desc, script, c) in queries.items():
        text = reports[k]
        require(
            digest(script.encode()) == k
            and d["measurements"][k]
            == dict(corner=c, sha256=digest(text.encode()), **retime(text, desc)),
            "different signed timing",
        )
    print(
        layout,
        len(links),
        "claims",
        len(queries),
        "distinct",
        Counter(v["status"] for v in d["measurements"].values()),
    )
    return {k: d["measurements"][q] for k, q in links.items()}


def verdict(choice, limits, points):
    a = choice["prediction"]
    check_record(a, limits)
    first = a["intervals"]["25"] is not None
    result = {
        "sdf": first,
        "order": a["order"],
        "joint": False,
        "usable": False,
        "replay": False,
        "opposite": False,
        "matched": False,
        "either_order": False,
    }
    if any(z["status"] != "exact" for v in points.values() for z in v):
        return result
    t = {k: [[v["required_fs"]] * 2 for v in row] for k, row in points.items()}
    fitted = m.record(t, limits, a["order"])
    envelope = m.record(m.union_envelope(a["period_fs"], t), limits, a["order"])
    other = next(v for v in m.ORDERS if v != a["order"])
    joint = check_record(envelope, limits)["common"] > 50_000
    matched = check_record(fitted, limits)["matched"] > 50_000
    second = distinct_order(t, limits, a["order"])
    opposite = distinct_order(t, limits, other)
    require(not joint or first and second, "invalid intersection")
    result.update(
        replay=second,
        opposite=opposite,
        usable=True,
        joint=joint,
        fit=fitted,
        envelope=envelope,
        matched=matched,
        either_order=second or opposite,
    )
    return result


def analyze(raw=False, fetch=False):
    plans = population()
    manifest = receipts.sources("period", raw, fetch)
    trials = {}
    for layout, plan in plans.items():
        values = audit_paths(plan, manifest, layout)
        if raw or fetch:
            _, files = monitor.inspect(layout, fetch)
            with gzip.open(m.ROOT / "census.json.gz", "rb") as f:
                catalog = json.load(f)
            backwards.recount(
                files["submission/" + replay.TOP + ".v"],
                m.LAYOUTS[layout],
                plan["comparisons"],
                catalog,
            )
        for case, row in plan["comparisons"].items():
            results = {}
            for policy, probe in row["chosen"].items():
                points = {
                    c: [values[f"{case}/{policy}/{c}/{lane}"] for lane in row["lanes"]]
                    for c in m.CORNERS
                }
                results[policy] = verdict(probe, plan["controls_fs"], points)
            trials[case] = results
    require(not manifest, "unknown records")
    totals = {}
    for policy in m.POLICIES:
        entries = [d[policy] for d in trials.values() if policy in d]
        counts = {
            k: sum(t[k] for t in entries)
            for k in (
                "usable",
                "sdf",
                "replay",
                "matched",
                "joint",
                "opposite",
                "either_order",
            )
        }
        counts.update(
            planned=8,
            present=len(entries),
            both=sum(t["sdf"] and t["replay"] for t in entries),
        )
        totals[policy] = counts
        print(policy, counts)
    return {
        "forecast": replay.PREDICTIONS,
        "physical": False,
        "decision": "HOLD",
        "trials": trials,
        "totals": totals,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--population-only", action="store_true")
    opts = cli.parse_args()
    if opts.population_only:
        population()
    else:
        payload = formatted(analyze(opts.raw, opts.fetch))
        file = m.ROOT / "result.json"
        if opts.write:
            with file.open("xb") as stream:
                stream.write(payload)
        require(file.read_bytes() == payload, "different decision or status")
