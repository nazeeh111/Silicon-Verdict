"""Recount the executed controls and replay every locked comparison in integer fs."""

import argparse
import gzip
import json
from collections import Counter
from decimal import Decimal
from functools import cache

from manufacturing import monitor
from manufacturing.records import TOP, digest, formatted, require

from .. import receipts
from ..period import backwards
from ..period import check as first
from ..period import model as m
from ..period import replay as baseline
from . import replay

ROOT = receipts.ROOTS["pulses"]
METHODS = (*m.POLICIES, "executed")
ALLOWANCE = 250_000


@cache
def groups(bit):
    """Four disjoint strata by the original bit in both bytes."""
    a, b = (backwards.population(i).before for i in (bit % 8, 8 + bit % 8))
    return sorted([a & b, a & ~b, b & ~a, backwards.FULL ^ (a | b)])


def audit_groups(logic):
    require(len(logic["census"]) == 16, "must test all 16 launch bits")
    floors = {}
    seen = set()
    for c in m.CORNERS:
        t = logic["clock"][c]
        x = t["worst"]
        floors[c] = 2000 * (x["limit_ps"] + x["open_ps"] - x["close_ps"])
        require(
            t["registers"] == 400 and floors[c] == x["period_fs"] > 0, "clock width"
        )
    for bit, row in enumerate(logic["census"]):
        regs = {"edges[3]", f"lane_1.sampled[{bit % 8}]", f"lane_14.sampled[{bit % 8}]"}
        if bit < 8:
            regs.add(f"lane_0.sampled[{bit}]")
        require(
            row["bit"] == bit
            and row["endpoints"] == 304
            and row["admitted"] == 65536
            and sorted(regs) == row["switching"]
            and row["stable"] == 304 - len(regs),
            "control register census",
        )
        for mask, group in zip(groups(bit), row["classes"], strict=True):
            require(
                group["mask"] == backwards.mask_hash(mask) and group["count"] == 16384,
                "control mask",
            )
            paths = []
            for key in group["controls"]:
                p = logic["controls"][key]
                require(digest(formatted(p)) == key, "incorrect path")
                seen.add(key)
                paths.append(p)
            require(
                [p["register"] for p in paths] == sorted(regs), "missing reference path"
            )
            for c in m.CORNERS:
                times = [p["timing"][c]["period_ps"][1] * 1000 for p in paths]
                require(
                    group["ceiling_fs"][c] == max([floors[c], *times]), "control limit"
                )
    require(seen == logic["controls"].keys(), "unused controls")
    return floors


def audit_choice(item, group, order, t):
    require(
        item["control_paths"] == group["controls"]
        and item["control_fs"] == group["ceiling_fs"],
        "wrong active path",
    )
    require(
        item["prediction"]["order"] == order and item["prediction"]["period_fs"] == t,
        "wrong arithmetic selection",
    )
    for c in m.CORNERS:
        require(
            t[c]
            == [[1000 * x for x in p["timing"][c]["period_ps"]] for p in item["paths"]],
            "period disagrees with route",
        )
    first.check_record(item["prediction"], item["control_fs"])


def rerank(original, row, census, cuts, logic):
    """Reconstruct all split class scores without the ranking or scoring functions."""
    require(
        original["lanes"] == row["lanes"] and set(row["chosen"]) == set(METHODS),
        "contrast or choice changed",
    )
    best = None
    counts = Counter(withheld=0)
    require(len(cuts) == len(census["rows"]), "arithmetic coverage")
    for out, bit, word, n, h, t in census["rows"]:
        parts = cuts[f"{out}_{bit}_{h}"]
        sizes = 0
        prev = -1
        first_word = 65536
        for i, w, size, key in parts:
            unit = logic["census"][bit]["classes"][i]
            mask = groups(bit)[i]
            require(
                prev < i
                and i < 4
                and 0 <= w < 65536
                and mask & (1 << w)
                and size > 0
                and size <= 16384
                and len(key) == 64,
                "invalid split",
            )
            prev = i
            first_word = min(first_word, w)
            sizes += size
            counts.update(classes=1, eligible=size)
            for j, order in enumerate(("direct", "alternative")):
                score = first.margins(t, unit["ceiling_fs"], order)["common"]
                for radius in (0, 25, 50):
                    if score > radius * 2000:
                        counts[f"{order}_{radius}ps"] += size
                rank = (-score, j, out, bit, w)
                if best is None or rank < best[0]:
                    best = rank, t, unit
        require(sizes == n and first_word == word, "incomplete arithmetic class")
    require(dict(counts) == row["counts"], "incorrect census")
    require(best is not None, "empty contrast")
    (loss, index, out, bit, w), t, unit = best
    chosen = row["chosen"]["executed"]
    require(
        (chosen["output"], chosen["flipped"], chosen["initial"]) == (out, bit, w)
        and chosen["prediction"]["gaps_fs"]["common"] == -loss,
        "wrong optimal word",
    )
    audit_choice(chosen, unit, m.ORDERS[index], t)
    for key in m.POLICIES:
        old, new = original["chosen"][key], row["chosen"][key]
        require(
            all(new[k] == v for k, v in old.items() if k != "prediction"),
            "prior probe retuned",
        )
        bit = old["flipped"]
        (idx,) = [i for i, y in enumerate(groups(bit)) if (y >> old["initial"]) & 1]
        unit = logic["census"][bit]["classes"][idx]
        audit_choice(
            new, unit, old["prediction"]["order"], old["prediction"]["period_fs"]
        )
    return counts


def read(layout, plan, index, net_hash):
    name = layout + "-timing.json"
    doc = receipts.read(index, ROOT / name, name)
    member = layout + "-paths.json"
    with gzip.open(ROOT / (member + ".gz"), "rb") as f:
        body = f.read(12_000_000)
    require(digest(body) == index.pop("audit/" + member), "changed path receipt")
    reports = json.loads(body)
    scenes, links, queries = replay.requests(plan)
    gate = doc["gate"]
    require(
        doc["label"] == layout
        and doc["physical"] is doc["approved"] is False
        and doc["lock"] == replay.LOCK
        and doc["links"] == links
        and reports.keys() == queries.keys() == doc["results"].keys(),
        "wrong run or dropped timing reports",
    )
    require(
        gate["netlist_sha256"] == net_hash
        and gate["vectors"] == len(scenes)
        and gate["claims"] == sum(map(len, scenes.values()))
        and gate["value_checks"] == len(scenes) * 48
        and gate["deliberate_polarity_fault"] == "detected"
        and gate["side_pins"] > 0
        and gate["switching_pins"] > 0,
        "gate tests",
    )
    out = {}
    for k, (desc, script, c) in queries.items():
        text = reports[k]
        data = first.retime(text, desc)
        require(
            k == digest(script.encode())
            and doc["results"][k]
            == dict(corner=c, sha256=digest(text.encode()), **data),
            "timing sign or value",
        )
        if data["status"] == "exact":
            row = json.loads(text, parse_float=Decimal)["checks"][0]
            setup = Decimal(row["margin"]) * 10**15
            # Reconstruct unguarded arrival relative to the capture clock, including
            # the common-path pessimism adjustment. Validate before any rounding.
            rel = (
                Decimal(row["data_arrival_time"])
                - Decimal(row["target_clock_path"][-1]["arrival"])
                - Decimal(row["crpr"])
            )
            v = rel * 10**15
            require(
                abs(v + setup + ALLOWANCE - data["required_fs"]) < 10,
                "STA components disagree",
            )
            data["arrival_fs"] = int(v.to_integral_value())
        out[k] = data
    counts = Counter(r["status"] for r in out.values())
    print(
        layout,
        len(scenes),
        "trials",
        len(links),
        "assignments",
        len(out),
        "unique",
        dict(counts),
        flush=True,
    )
    return {k: out[v] for k, v in links.items()}


def score(models, order):
    """Keep each H paired with its own control. Use a common pulse for all models."""
    require(1 <= len(models) <= 2 and order in m.ORDERS, "wrong model")
    h = 20_000_000
    widths = []
    intervals = {}
    first_idx = 0 if order == "direct" else 2
    for c in m.CORNERS:
        f, s, controls = [], [], []
        for bounds, limit in models:
            ts = bounds[c]
            require(
                len(ts) == 4
                and type(limit[c]) is int
                and 0 < limit[c] < 20_000_000
                and all(
                    type(a) is int and type(b) is int and 0 < a <= b < 20_000_000
                    for a, b in ts
                ),
                "invalid times",
            )
            h = min(h, min(a - limit[c] for a, b in ts))
            f.extend(x[1] for x in ts[first_idx : first_idx + 2])
            s.extend(x[0] for x in ts[2 - first_idx : 4 - first_idx])
            controls.append(limit[c])
        widths.append(min(s) - max(f))
        intervals[c] = (max(f + controls), min(s))
    w = min(widths)
    nominal = {}
    for r in m.RADII:
        step = 1000 * r
        raw = {c: (lo + step, hi - step) for c, (lo, hi) in intervals.items()}
        literal = all(a < b for a, b in raw.values())
        good = min(h, w) > 2 * step
        require(not good or literal, "empty common period")
        openings = (
            {
                c: {
                    "lower_fs": a,
                    "upper_fs": b,
                    "midpoint_twice_fs": a + b,
                    "half_width_twice_fs": b - a,
                }
                for c, (a, b) in raw.items()
            }
            if literal
            else None
        )
        nominal[str(r)] = {"qualifies": good, "literal": literal, "intervals": openings}
    return {
        "control_fs": h,
        "separation_fs": w,
        "score_fs": min(h, w),
        "sensitivity": nominal,
    }


def arrivals(item, points):
    """A guarded slow setup threshold alone predicts no wrong bit.

    For every literal SDF midpoint compare both nominal slow copies with the
    actual unguarded setup and D arrival estimates. This is a diagnostic only.
    """
    t = item["prediction"]
    idx = 2 if t["order"] == "direct" else 0
    timing = score([(t["period_fs"], item["control_fs"])], t["order"])
    chosen = timing["sensitivity"]["25"]["intervals"]
    if not chosen:
        return None
    out = {}
    for c, step in chosen.items():
        slow = []
        for i in (idx, idx + 1):
            p = item["paths"][i]
            q = p["timing"][c]
            setup = [1000 * z - ALLOWANCE for z in q["period_ps"]]
            d = [a - 1000 * s for a, s in zip(setup, q["setup_ps"], strict=True)]
            center = step["midpoint_twice_fs"]
            entry = {
                "lane": p["lane"],
                "sdf_setup_fs": setup,
                "sdf_arrival_fs": d,
                "sdf_setup_clears": 2 * setup[1] < center,
                "sdf_arrival_late": 2 * d[0] > center,
            }
            if points is not None:
                value = points[c][i]
                entry.update(
                    sta_setup_fs=value["required_fs"] - ALLOWANCE,
                    sta_arrival_fs=value["arrival_fs"],
                    sta_setup_clears=2 * (value["required_fs"] - ALLOWANCE) < center,
                    sta_arrival_late=2 * value["arrival_fs"] > center,
                )
            slow.append(entry)
        out[c] = {"midpoint_twice_fs": step["midpoint_twice_fs"], "slow": slow}
    return out


def verdict(row, key, case, values, floor):
    item = row["chosen"][key]
    t = item["prediction"]
    before = (t["period_fs"], item["control_fs"])
    order = t["order"]
    data = score([before], order)
    require(
        data["score_fs"] == t["gaps_fs"]["common"]
        and all(
            data["sensitivity"][r]["qualifies"] == (x is not None)
            and (x is None or data["sensitivity"][r]["intervals"] == x)
            for r, x in t["intervals"].items()
        ),
        "different frozen score",
    )
    points = {}
    controls = {}
    for c in m.CORNERS:
        prefix = f"{case}/{key}/{c}/"
        points[c] = [values[prefix + str(l)] for l in row["lanes"]]
        controls[c] = [
            v
            for k, v in values.items()
            if k.startswith(prefix) and not k.removeprefix(prefix).isdecimal()
        ]
        require(
            len(controls[c]) == len(item["control_paths"]) >= 3, "control path count"
        )
    usable = all(
        x["status"] == "exact" for c in m.CORNERS for x in points[c] + controls[c]
    )
    result = {
        "usable": usable,
        "sdf": data,
        "order": order,
        "sta": None,
        "joint": None,
        "reverse_sta": None,
        "diagnostic": arrivals(item, points if usable else None),
    }
    if not usable:
        return result
    fitted = {c: [[r["required_fs"]] * 2 for r in points[c]] for c in m.CORNERS}
    limit = {
        c: max(floor[c], *(t["required_fs"] for t in controls[c])) for c in m.CORNERS
    }
    second = (fitted, limit)
    other = m.ORDERS[order == "direct"]
    result.update(
        sta=score([second], order),
        reverse_sta=score([second], other),
        joint=score([before, second], order),
        sta_control_fs=limit,
        sta_period_fs=fitted,
    )
    for r in ("0", "25", "50"):
        joint = result["joint"]["sensitivity"][r]
        if joint["qualifies"]:
            require(
                all(result[k]["sensitivity"][r]["qualifies"] for k in ("sdf", "sta")),
                "impossible joint",
            )
    return result


def analyze(raw=False, fetch=False):
    plans, parts = replay.plans()
    old, census = baseline.lock()
    require(parts.keys() == census.keys(), "partitioned contrasts")
    index = receipts.sources("pulses", raw, fetch)
    totals = Counter()
    probes = {}
    for name, plan in plans.items():
        prior = old[name]
        require(
            plan["layout"] == prior["gds_sha256"]
            and plan["comparisons"].keys() == prior["comparisons"].keys(),
            "layout or task changed",
        )
        floor = audit_groups(plan["logic"])
        values = read(name, plan, index, prior["netlist_sha256"])
        for case, row in plan["comparisons"].items():
            counts = rerank(
                prior["comparisons"][case],
                row,
                census[case],
                parts[case],
                plan["logic"],
            )
            totals.update(counts)
            probes[case] = {k: verdict(row, k, case, values, floor) for k in METHODS}
        if raw or fetch:
            from . import backcheck

            files = monitor.inspect(name, fetch)[1]
            net = files["submission/" + TOP + ".v"]
            backcheck.audit(files, net, prior, plan, parts, census, name)
    require(not index and len(probes) == 8, "unused record or missing contrast")
    print("Population", dict(totals))
    summary = {}
    for k in METHODS:
        rows = [r[k] for r in probes.values()]
        stats = {"planned": 8, "usable": sum(r["usable"] for r in rows)}
        for v in ("sdf", "sta", "joint", "reverse_sta"):
            stats[v] = {}
            for radius in ("0", "25", "50"):
                seq = [r[v]["sensitivity"][radius] for r in rows if r[v]]
                stats[v][radius] = {
                    z: sum(a[z] for a in seq) for z in ("literal", "qualifies")
                }
        summary[k] = stats
        print(k, {v: stats[v]["25"] for v in ("sdf", "sta", "joint", "reverse_sta")})
    return {
        "forecast": replay.LOCK,
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "counts": totals,
        "probes": probes,
        "summary": summary,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--write", action="store_true")
    opts = cli.parse_args()
    doc = formatted(analyze(opts.raw, opts.fetch))
    path = ROOT / "result.json"
    if opts.write:
        with path.open("xb") as stream:
            stream.write(doc)
    require(path.read_bytes() == doc, "changed outcomes")
