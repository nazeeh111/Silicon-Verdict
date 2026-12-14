"""Rerank the complete frozen class inventory and construct the winning gate probes."""

import argparse
from collections import Counter
from decimal import Decimal
from functools import cache

from characterization.library import verify
from manufacturing import monitor
from manufacturing.records import TOP, digest, formatted, require

from .. import physical
from ..period import backwards, search
from ..period import replay as first
from ..pulses import choose, delay
from ..pulses import replay as pulse
from . import model as m

C = m.base.CORNERS
METHODS = (*choose.POLICIES, "stored")


def state(task, word, out, bit):
    a, b = backwards.FAC[task]
    change = word ^ (1 << bit)
    x = (a * (word % 256) + b * (word // 256)) & 255
    y = (a * (change % 256) + b * (change // 256)) & 255
    require((x ^ y) & (1 << out), "unchanged output")
    return (x >> out) & 1


def groups(logic):
    ceilings = []
    for layer in logic["census"]:
        row = []
        for group in layer["classes"]:
            paths = [logic["controls"][k] for k in group["controls"]]
            row.append(
                {
                    c: max(
                        v["timing"][c]["period_ps"][1] * 1000 - m.IMPLICIT
                        for v in paths
                    )
                    for c in C
                }
            )
        ceilings.append(row)
    return ceilings


def checks(net, corners, lanes):
    values = []
    for out in range(8):
        cells = [net[f"lane_{i}.sampled[{out}]"][1] for i in lanes]
        values.append(
            {
                c: {
                    str(p): [
                        [1000 * db.setup[ff, p][0], 1000 * db.hold[ff, p][1]]
                        for ff in cells
                    ]
                    for p in (0, 1)
                }
                for c, db in corners.items()
            }
        )
    return values


def enumerate_case(task, census, parts, library, ceilings, floor, hold):
    totals = Counter()
    success = {
        str(g): {str(r): Counter(direct=0, alternative=0) for r in m.base.RADII}
        for g in m.GUARDS
    }
    best = None
    witness = None
    table = []
    for out, bit, w, size, sha, t in census["rows"]:
        key = f"{out}_{bit}_{sha}"
        assigned = 0
        for idx, word, n, h in parts[key]:
            assigned += n
            before = state(task, word, out, bit)
            limit = ceilings[bit][idx]
            array = m.arrivals(t, library[out], before, limit)
            signed = []
            for g in m.GUARDS:
                sides = []
                for order in m.base.ORDERS:
                    width, _ = m.aperture([array], floor, hold, order, g)
                    for r in m.base.RADII:
                        if width > r * 2000 and min(hold.values()) > r * 1000:
                            success[str(g)][str(r)][order] += n
                    if g == 0:
                        rank = m.base.rank(width, order, out, bit, word)
                        if best is None or rank > best:
                            best = rank
                            witness = {
                                "output": out,
                                "flipped": bit,
                                "initial": word,
                                "direction": order,
                                "group": idx,
                                "before": before,
                                "mask": h,
                                "periods": t,
                                "sdf": array,
                            }
                    sides.append(width)
                require(min(sides) <= 0, "both directions claimed")
                signed.extend(sides)
            table.append((key, idx, word, n, before, *signed))
            totals.update(eligible=n, classes=1)
        require(size == assigned, "coverage")
    require(witness and len(table) == totals["classes"], "census")
    return {
        "totals": dict(totals),
        "counts": success,
        "order_digest": digest(formatted(table)),
        "winner": witness,
    }


def describe(key, item, floor, hold, logic, library, ceilings):
    task = key.split("_")[0]
    out, bit, word = (item[k] for k in ("output", "flipped", "initial"))
    edge = state(task, word, out, bit)
    (idx,) = [
        i
        for i, g in enumerate(logic["census"][bit]["classes"])
        if g["controls"] == item["control_paths"]
    ]
    period = item["prediction"]["period_fs"]
    order = item["prediction"]["order"]
    t = m.arrivals(period, library[out], edge, ceilings[bit][idx])
    require(
        all(p["path"][-1][1] == edge for p in item["paths"]),
        "different transition directions",
    )
    return {
        "order": order,
        "before": edge,
        "sdf": t,
        "forecast": m.record([t], floor, hold, order),
    }


def recover(dev, winner, lanes, logic, cache):
    out, bit, w = [winner[k] for k in ("output", "flipped", "initial")]
    group = logic["census"][bit]["classes"][winner["group"]]
    (selected,) = [
        (quad, t)
        for mask, quad, t in search.tuples(lanes, cache(bit), out)
        if (mask >> w) & 1
    ]
    quad, t = selected
    require(t == winner["periods"], "retimed route")
    proposal = search.proposal(
        dev, lanes, quad, t, group["ceiling_fs"], winner["direction"], out, bit, w
    )
    return dict(
        proposal, control_fs=group["ceiling_fs"], control_paths=group["controls"]
    )


def generate(fetch=False):
    verify()
    require(digest((m.ROOT / "plan.md").read_bytes()) == m.PLAN, "different experiment")
    plans, census = first.lock()
    active, parts = pulse.plans()
    layouts = monitor.validated()
    result = {}
    for name, tasks in m.base.LAYOUTS.items():
        assembly = plans[name]
        layout = layouts[name]
        logic = active[name]["logic"]
        ceilings = groups(logic)
        floor = {c: logic["clock"][c]["worst"]["period_fs"] for c in C}
        hold = {
            c: min(
                int(Decimal(str(q["min"])) * 1000)
                for q in layout["timing"][c]["held"]["paths_ps"].values()
            )
            - 1
            for c in C
        }
        data = monitor.inspect(name, fetch)[1]
        net = data["submission/" + TOP + ".v"]
        driver = backwards.design(net)
        views = {}
        for c, h in assembly["sdf_sha256"].items():
            (raw,) = [
                v for k, v in data.items() if k.endswith(".sdf") and digest(v) == h
            ]
            views[c] = delay.View(raw, driver)
        dev, delays, hashes = search.source(name, layout, False)
        require(hashes == assembly["sdf_sha256"], "timing provenance")
        print(name, hold, floor, flush=True)
        comparisons = {}
        for i, task in enumerate(tasks):
            start = 2 + 6 * i
            cones = {j: dev.cone(j) for j in range(start, start + 6)}
            coefficients = physical.TRIALS[name].PAIR[i]

            @cache
            def obtain(
                bit, cones=cones, dev=dev, delays=delays, coefficients=coefficients
            ):
                return search.bank_routes(dev, cones, coefficients, bit, delays)

            for arm in m.base.ARMS:
                key = task + "_" + arm
                earlier = active[name]["comparisons"][key]
                lanes = earlier["lanes"]
                endpoint = checks(driver, views, lanes)
                scores = enumerate_case(
                    task, census[key], parts[key], endpoint, ceilings, floor, hold
                )
                selected = recover(dev, scores["winner"], lanes, logic, obtain)
                choices = dict(earlier["chosen"], stored=selected)
                checked = {
                    k: describe(key, item, floor, hold, logic, endpoint, ceilings)
                    for k, item in choices.items()
                }
                require(
                    checked["stored"]["sdf"] == scores["winner"]["sdf"], "wrong readout"
                )
                comparisons[key] = {
                    "lanes": lanes,
                    "timing": endpoint,
                    "population": scores,
                    "stored": selected,
                    "evaluations": checked,
                }
                print(
                    key,
                    "best",
                    scores["winner"]["initial"],
                    scores["winner"]["direction"],
                    [checked[k]["forecast"]["0"]["width_fs"] for k in METHODS],
                    scores["counts"]["0"],
                    flush=True,
                )
            obtain.cache_clear()
        result[name] = {
            "gds": assembly["gds_sha256"],
            "hold_fs": hold,
            "duty_floor_fs": floor,
            "controls_fs": ceilings,
            "comparisons": comparisons,
        }
    return {
        "layouts": result,
        "previous": pulse.LOCK,
        "plan": m.PLAN,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = formatted(generate(args.fetch))
    f = m.ROOT / "selection.json"
    if not args.check:
        with f.open("xb") as stream:
            stream.write(data)
    require(f.read_bytes() == data, "different selection")
    print(len(data), digest(data))
