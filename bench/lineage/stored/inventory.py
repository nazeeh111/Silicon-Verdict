"""Independently enumerate old-versus-new feasibility before any minimum-path STA."""

import argparse
import json
from collections import Counter

from manufacturing import monitor
from manufacturing.records import TOP, digest, formatted, require

from .. import screen
from ..period import backwards, replay
from ..period import model as base
from ..pulses import backcheck, delay
from ..pulses import check as previous
from ..pulses import replay as prior
from . import model

METHODS = (*previous.METHODS, "stored")
LOCK = "8f28b7d4adab1e6aba251c6bfe05253e9d1b1ebca2dfe7d1519a2cbfd0b05af3"


def locked():
    raw = (model.ROOT / "selection.json").read_bytes()
    require(digest(raw) == LOCK, "selection changed")
    data = json.loads(raw)
    require(
        data["approved"] is data["physical"] is False
        and data["decision"] == "HOLD"
        and data["previous"] == prior.LOCK
        and data["plan"] == model.PLAN == digest((model.ROOT / "plan.md").read_bytes())
        and set(data["layouts"]) == set(base.LAYOUTS),
        "unverified precommit",
    )
    return data["layouts"]


def interval(views, floor, order, g):
    """Enumerate the old vs every competing new limit, allowing cross-view pairs."""
    require(order in ("direct", "alternative"), "unsupported direction")
    new, old = ((0, 1), (2, 3)) if order == "direct" else ((2, 3), (0, 1))
    lows = {}
    highs = {}
    width = 10**12
    for c in ("ff", "tt", "ss"):
        latest = [row[c][i][1] + g * 1000 for row in views for i in (*new, 4)] + [
            floor[c]
        ]
        earliest = [row[c][i][0] - g * 1000 for row in views for i in old]
        lows[c] = max(latest)
        highs[c] = min(earliest)
        width = min(width, min(a - b for a in earliest for b in latest))
    return width, lows, highs


def compare(views, floor, hold, order):
    result = {}
    for g in (0, 250):
        width, lows, highs = interval(views, floor, order, g)
        summary = {}
        for r in (0, 25, 50):
            edges = {}
            for c in lows:
                a, b = lows[c] + 1000 * r, highs[c] - 1000 * r
                if b > a and hold[c] > 1000 * r:
                    edges[c] = {
                        "lower_fs": a,
                        "upper_fs": b,
                        "midpoint_twice_fs": a + b,
                        "half_width_twice_fs": b - a,
                    }
            good = len(edges) == 3
            summary[str(r)] = {
                "passes": good,
                "width_fs": width - 2000 * r,
                "open_fs": edges if good else {},
            }
        result[str(g)] = {"width_fs": width, "uncertainty": summary}
    return result


def derive(timing, checks, direction, control):
    result = {}
    for c, paths in timing.items():
        u = checks[c][str(direction)]
        require(len(u) == len(paths) == 4, "four arithmetic copies")
        cells = []
        for i, (early, late) in enumerate(paths):
            setup, hold = u[i]
            old = early - 250000 - setup
            if hold > 0:
                old -= hold
            new = late - 250000
            require(0 < old <= new < 20_000_000, "impossible time")
            cells.append([old, new])
        result[c] = cells + [[control[c]] * 2]
    return result


def recount(key, item, census, parts, layout, logic, old):
    task = key.split("_")[0]
    floor, hold = layout["duty_floor_fs"], layout["hold_fs"]
    seen = []
    count = Counter()
    dist = {
        str(g): {str(r): {"direct": 0, "alternative": 0} for r in (0, 25, 50)}
        for g in (0, 250)
    }
    optimum = None
    require(len(census["rows"]) == len(parts), "missing class")
    for out, bit, first, total, sha, periods in census["rows"]:
        ident = f"{out}_{bit}_{sha}"
        rows = parts[ident]
        require(
            min(row[1] for row in rows) == first
            and sum(row[2] for row in rows) == total,
            "incomplete split",
        )
        answers = backwards.expected(task)[out]
        for i, word, n, h in rows:
            level = answers >> word & 1
            require(
                (answers >> (word ^ (1 << bit)) & 1) != level,
                "no arithmetic transition",
            )
            limits = layout["controls_fs"][bit][i]
            data = derive(periods, item["timing"][out], level, limits)
            count.update(classes=1, eligible=n)
            margins = []
            for g in (0, 250):
                for sign, order in enumerate(("direct", "alternative")):
                    width, _, _ = interval([data], floor, order, g)
                    margins.append(width)
                    if not g:
                        rank = (-width, sign, out, bit, word)
                        if optimum is None or rank < optimum:
                            optimum = rank
                            winner = {
                                "output": out,
                                "flipped": bit,
                                "initial": word,
                                "direction": order,
                                "group": i,
                                "before": level,
                                "mask": h,
                                "periods": periods,
                                "sdf": data,
                            }
                    for r in (0, 25, 50):
                        if min(hold.values()) > r * 1000 and width > r * 2000:
                            dist[str(g)][str(r)][order] += n
                require(min(margins[-2:]) <= 0, "counted twice")
            seen.append((ident, i, word, n, level, *margins))
    doc = item["population"]
    require(
        doc
        == {
            "totals": dict(count),
            "counts": dist,
            "order_digest": digest(formatted(seen)),
            "winner": winner,
        },
        "different count or optimum for " + key,
    )
    require(
        old["lanes"] == item["lanes"]
        and set(old["chosen"]) == set(previous.METHODS)
        and set(item["evaluations"]) == set(METHODS),
        "missing comparator",
    )
    choices = dict(old["chosen"], stored=item["stored"])
    for k, probe in choices.items():
        bit, word, out = map(probe.get, ("flipped", "initial", "output"))
        order = probe["prediction"]["order"]
        (i,) = [j for j, data in enumerate(previous.groups(bit)) if data >> word & 1]
        group = logic["census"][bit]["classes"][i]
        t = probe["prediction"]["period_fs"]
        if k == "stored":
            require(
                (
                    -item["evaluations"][k]["forecast"]["0"]["width_fs"],
                    int(order == "alternative"),
                    out,
                    bit,
                    word,
                )
                == optimum
                and winner["periods"] == t,
                "wrong winner",
            )
        previous.audit_choice(probe, group, order, t)
        direction = backwards.expected(task)[out] >> word & 1
        bounds = derive(
            t, item["timing"][out], direction, layout["controls_fs"][bit][i]
        )
        require(
            all(p["path"][-1][1] == direction for p in probe["paths"])
            and item["evaluations"][k]
            == {
                "order": order,
                "before": direction,
                "sdf": bounds,
                "forecast": compare([bounds], floor, hold, order),
            },
            "invalid record for " + key + "/" + k,
        )
    return choices, count


def physical_inputs(name, layout, plan, parts, census, ref, files):
    raw = files["submission/" + TOP + ".v"]
    require(digest(raw) == ref["netlist_sha256"], "replaced netlist")
    backcheck.logic_check(raw, plan["logic"])

    def audit(k, o, b, mask):
        answer = backwards.expected(k.split("_")[0])[o]
        require(answer & mask in (0, mask), "not a constant output direction")
        identified = []
        for i, stratum in enumerate(previous.groups(b)):
            z = stratum & mask
            if z:
                identified.append(
                    [
                        i,
                        (z & -z).bit_length() - 1,
                        z.bit_count(),
                        backwards.mask_hash(z),
                    ]
                )
        require(
            identified == parts[k][f"{o}_{b}_{backwards.mask_hash(mask)}"],
            "incomplete partition",
        )

    backwards.recount(
        raw, base.LAYOUTS[name], plan["comparisons"], census, verify_mask=audit
    )
    delay.audit(files, raw, ref, plan)
    net = backwards.design(raw)
    for corner, h in ref["sdf_sha256"].items():
        (sdf,) = [v for k, v in files.items() if k.endswith(".sdf") and digest(v) == h]
        db = delay.View(sdf, net)
        for case in layout["comparisons"].values():
            require(len(case["timing"]) == 8, "missing output")
            for out, checks in enumerate(case["timing"]):
                for i in (0, 1):
                    for pos, lane in enumerate(case["lanes"]):
                        _, ff, port, _ = net[f"lane_{lane}.sampled[{out}]"]
                        require(
                            port == "Q"
                            and checks[corner][str(i)][pos]
                            == [
                                1000 * min(db.setup[ff, i]),
                                1000 * max(db.hold[ff, i]),
                            ],
                            "wrong endpoint or direction",
                        )


def validate(raw=False, fetch=False):
    data = locked()
    current, parts = prior.plans()
    records = monitor.validated()
    ref, census = replay.lock()
    total = Counter()
    hits = Counter()
    for name, row in current.items():
        layout = data[name]
        logic = row["logic"]
        require(
            layout["gds"] == row["layout"] == ref[name]["gds_sha256"]
            and set(layout["comparisons"]) == set(row["comparisons"])
            and layout["duty_floor_fs"] == previous.audit_groups(logic),
            "changed experiment",
        )
        for c, w in records[name]["timing"].items():
            t = w["held"]
            screen.signs(t)
            require(
                layout["hold_fs"][c] + 1
                == min(screen.fs(q["min"]) for q in t["paths_ps"].values()),
                "minimum hold budget",
            )
        for b, stratum in enumerate(logic["census"]):
            for i, unit in enumerate(stratum["classes"]):
                for c in base.CORNERS:
                    worst = max(
                        logic["controls"][k]["timing"][c]["period_ps"][1]
                        for k in unit["controls"]
                    )
                    require(
                        layout["controls_fs"][b][i][c] == (worst - 250) * 1000,
                        "clipped control bound",
                    )
        for key, item in layout["comparisons"].items():
            comparator = row["comparisons"][key]
            comparator["chosen"], counts = recount(
                key, item, census[key], parts[key], layout, logic, comparator
            )
            total.update(counts)
            for k, rec in item["evaluations"].items():
                hits[k] += rec["forecast"]["0"]["uncertainty"]["25"]["passes"]
        if raw or fetch:
            physical_inputs(
                name,
                layout,
                row,
                parts,
                census,
                ref[name],
                monitor.inspect(name, fetch)[1],
            )
    require(total == Counter(classes=25180, eligible=11145688), "incomplete search")
    print(dict(total), dict(hits), flush=True)
    return data, current, ref


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    opts = cli.parse_args()
    validate(opts.raw, opts.fetch)
