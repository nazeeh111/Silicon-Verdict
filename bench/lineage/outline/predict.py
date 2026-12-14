"""Carry the 24 fixed tests into a new routed design without searching for substitutes."""

import argparse
import json
from decimal import Decimal
from functools import cache

from characterization.library import verify
from manufacturing.records import TOP, digest, formatted, require

from ..period import backwards, search
from ..period import model as m
from ..pulses import backcheck, controls, delay
from ..pulses import check as active
from ..stored import inventory
from ..stored import model as rules
from ..stored import search as strategy
from . import sources, stage


def tables(device, view, body):
    # Cross-check this design's structural census from its separate SDF parse.
    shape = (len(view.nets), body.count(b"(IOPATH "), len(view.setup), len(view.width))
    require(shape[2:] == (800, 800) and shape[1] > 0, "not a Johnson delay file")
    t = search.DelayTables.__new__(search.DelayTables)
    t.read_tables(body.decode(), search.search.View(device), shape)
    return t, list(shape)


def matched(selection, dev, routes, groups, logic, checks, limits, floor):
    word, bit, out = (selection[k] for k in ("initial", "flipped", "output"))
    lanes = selection["lanes"]
    order = selection["order"]
    hits = [
        (quad, times)
        for mask, quad, times in search.tuples(lanes, routes(bit), out)
        if mask >> word & 1
    ]
    if not hits:
        return None, None
    (found,) = hits
    quad, periods = found
    (idx,) = [i for i, row in enumerate(groups[bit]) if row[0] >> word & 1]
    _, paths, clock = groups[bit][idx]
    item = search.proposal(dev, lanes, quad, periods, clock, order, out, bit, word)
    require(item["stimulus"] == selection["stimulus"], "different data")
    item.update(control_fs=clock, control_paths=paths)
    unit = logic["census"][bit]["classes"][idx]
    active.audit_choice(item, unit, order, periods)
    (sign,) = {v["path"][-1][1] for v in item["paths"]}
    window = rules.arrivals(periods, checks[out], sign, limits[bit][idx])
    require(
        window == inventory.derive(periods, checks[out], sign, limits[bit][idx]),
        "different SDF bound",
    )
    # The static hold gate is evaluated separately from the signed interval widths.
    return item, {
        "before": sign,
        "order": order,
        "sdf": window,
        "unguarded_width_fs": inventory.interval([window], floor, order, 0)[0],
    }


def reverse(raw, plan, views):
    net = backwards.design(raw)
    cfg = plan["logic"]
    backcheck.logic_check(raw, cfg)
    complete = {}
    for key, d in plan["comparisons"].items():
        present = {k: v for k, v in d["chosen"].items() if v}
        complete[key] = {"chosen": present}
    positions = TransferredWords(plan)
    counts = backwards.recount(
        raw, m.LAYOUTS["later"], complete, verify_mask=positions.check
    )
    positions.finish()
    claims = [*cfg["controls"].values()]
    for row in complete.values():
        for v in row["chosen"].values():
            claims.extend(v["paths"])
    for c, db in views.items():
        require(db.widths() == cfg["clock"][c], "different pulse requirement")
        for p in claims:
            require(db.trace(p) == p["timing"][c], "changed SDF trace")
        for v in plan["comparisons"].values():
            for k, p in v["chosen"].items():
                if p is None:
                    continue
                out = p["output"]
                sign = (backwards.expected(v["task"])[out] >> p["initial"]) & 1
                times = []
                for lane, q in zip(v["lanes"], p["paths"], strict=True):
                    r = q["timing"][c]
                    skew = r["capture_minus_launch_ps"]
                    early = r["cell_ps"][0] + r["wire_ps"][0] - skew[1]
                    gate = net[f"lane_{lane}.sampled[{out}]"][1]
                    bound = early - max(0, max(db.hold[gate, sign]))
                    latest = (
                        r["cell_ps"][1]
                        + r["wire_ps"][1]
                        - skew[0]
                        + max(db.setup[gate, sign])
                    )
                    times.append([1000 * bound, 1000 * latest])
                ref = (
                    max(
                        db.trace(cfg["controls"][key])["period_ps"][1]
                        for key in p["control_paths"]
                    )
                    - 250
                )
                require(
                    v["evaluations"][k]["sdf"][c] == times + [[ref * 1000] * 2],
                    "mismatched arrival",
                )
    return counts


class TransferredWords:
    """Confirm every refusal as well as all claims from the backward path masks."""

    def __init__(self, plan):
        self.pending = {}
        self.present = set()
        self.expected = set()
        for key, rows in stage.locked()["cases"].items():
            for method, stimulus in rows.items():
                code = (key, method)
                group = (key, stimulus["output"], stimulus["flipped"])
                self.pending.setdefault(group, []).append((code, stimulus["initial"]))
                if plan["comparisons"][key]["chosen"][method] is not None:
                    self.expected.add(code)

    def check(self, key, out, bit, mask):
        for code, word in self.pending.get((key, out, bit), []):
            if mask >> word & 1:
                require(code not in self.present, "ambiguous path")
                self.present.add(code)

    def finish(self):
        require(self.expected == self.present, "unsupported or missing transfer")


def build(shape, fetch=False):
    verify()
    frame = stage.locked()
    info, files = sources.inspect(shape, fetch)
    raw = files["submission/" + TOP + ".v"]
    net = backwards.design(raw)
    dev = search.Net(raw, 400)
    views = {}
    timing = {}
    sizes = {}
    sha = {}
    for c, (name, _) in search.SDF.items():
        body = files[f"final/sdf/nom_{name}/{TOP}__nom_{name}.sdf"]
        sha[c] = digest(body)
        views[c] = delay.View(body, net)
        timing[c], sizes[c] = tables(dev, views[c], body)
    groups, logic = controls.audit(shape, dev, timing)
    floor = active.audit_groups(logic)
    limits = strategy.groups(logic)
    tests = {}
    for i, task in enumerate(("sub", "fir57")):
        start = 2 + 6 * i
        cones = {l: dev.cone(l) for l in range(start, start + 6)}

        @cache
        def routes(bit, cones=cones, task=task):
            return search.bank_routes(dev, cones, backwards.FAC[task], bit, timing)

        for arm in m.ARMS:
            name = task + "_" + arm
            assigned = frame["cases"][name]
            lanes = assigned["stored"]["lanes"]
            checks = strategy.checks(net, views, lanes)
            chosen = {}
            evals = {}
            for k, x in assigned.items():
                require(x["lanes"] == lanes, "changed copy order")
                chosen[k], evals[k] = matched(
                    x, dev, routes, groups, logic, checks, limits, floor
                )
            tests[name] = {
                "task": task,
                "lanes": lanes,
                "chosen": chosen,
                "evaluations": evals,
            }
            print(
                name,
                "SDF widths in fs",
                [
                    None if evals[k] is None else evals[k]["unguarded_width_fs"]
                    for k in inventory.METHODS
                ],
                flush=True,
            )
        routes.cache_clear()
    plan = {
        "assignment": stage.LOCK,
        "physical": False,
        "approved": False,
        "footprint": shape,
        "sdf_sha256": sha,
        "sdf_census": sizes,
        "gds_sha256": info["gds_sha256"],
        "netlist_sha256": digest(raw),
        "logic": logic,
        "duty_floor_fs": floor,
        "flow_min_hold_floor_fs": int(Decimal(str(info["hold_slack_ns"])) * 1_000_000),
        "comparisons": tests,
    }
    # Re-read the serialized representation. The two readers use tuples and lists.
    plan = json.loads(formatted(plan))
    plan["coverage"] = reverse(raw, plan, views)
    if shape == "1x2":
        reference = inventory.locked()["later"]["comparisons"]
        for name, row in tests.items():
            for k, v in row["evaluations"].items():
                orig = reference[name]["evaluations"][k]
                require(
                    all(v[p] == orig[p] for p in ("before", "order", "sdf"))
                    and v["unguarded_width_fs"] == orig["forecast"]["0"]["width_fs"],
                    "reference reconstruction",
                )
        print("Verified 24 original readouts and their full path inventory.")
    return plan


def registered(shape):
    body = (sources.BASE / shape / "prediction.json").read_bytes()
    key = digest(body)
    data = json.loads(body)
    require(
        data["footprint"] == shape
        and data["assignment"] == stage.LOCK
        and data["physical"] is data["approved"] is False,
        "unregistered controls",
    )
    return data, key


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shape", nargs="+", choices=stage.SIZES)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--write", action="store_true")
    opts = parser.parse_args()
    for shape in opts.shape:
        data = build(shape, opts.fetch)
        payload = formatted(data)
        print(shape, len(payload), digest(payload))
        if shape != "1x2":
            f = sources.BASE / shape / "prediction.json"
            if opts.write:
                with f.open("xb") as stream:
                    stream.write(payload)
            require(f.read_bytes() == payload, "changed SDF results")
