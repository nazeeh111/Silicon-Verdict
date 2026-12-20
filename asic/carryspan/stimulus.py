"""Evaluate the locked signed schedules and test the withheld Boolean forecast."""

import argparse
import json
from functools import lru_cache
from pathlib import Path

from asic.carryline import delivery as original
from asic.carryline import repaired
from asic.carryline import timing as large
from asic.recurrence import archives
from characterization.exercise.model import expression
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import assay, cover, delivery, holdout, masking, path, schedule, sidepins, timing

LOCK = "8b9ff1ccc956fb76f1b1311ee71c62b9b78a35fff3700cbf1930534f14e0a569"
POLICIES = ("broadcast", "private")


def trials():
    content = schedule.LOCK.read_bytes()
    require(digest(content) == LOCK, "changed test inputs")
    return json.loads(content)["layouts"]


def read_chip(group, mode, fetch):
    if group == "original":
        return original.read(mode, fetch)
    if group == "span":
        return delivery.read(mode, fetch)
    return repaired.read(group, mode, fetch)


def timings(group, fetch):
    if group == "seven":
        _, receipt = schedule.holdout_paths()
        return archives.raw(receipt, schedule.JOB, fetch)
    return masking.inputs(group, fetch)


def paths_for(net, census, raw, sign, table, width):
    model = timing if width in (64, 128) else large
    groups = model.groups(width) if width < 256 else model.groups()
    result = {}
    for view in large.OBSERVATIONS:
        selected = []
        for key, indices in groups[:-1]:
            item = raw["views"][view]["files"][key + "_" + sign + ".json"]
            rows = model.rows(model.unpack(item), census)
            require(set(rows) == set(indices), "endpoint set")
            for j in indices:
                src, fs, row = rows[j]
                points = row["source_path"]
                require(
                    j == len(selected)
                    and src == width + 32
                    and row["startpoint"] == net.state[288] + "/Q"
                    and row["endpoint"] == net.state[j] + "/D"
                    and row["endpoint"] == points[-1]["pin"]
                    and points[0]["pin"] == row["startpoint"]
                    and len(points) % 2 == 0
                    and len(points) >= 4,
                    "topology",
                )
                start = sidepins.EDGES[points[0]["sv_transition"]]
                end = sidepins.EDGES[points[-1]["sv_transition"]]
                required = cover.SIGNS[sign]
                require(
                    start == required and (view != "bypass" or end == required),
                    "carry edge",
                )
                if view == "arithmetic":
                    require(
                        tuple(table[j]) == cover.clause(j % 32, start, end),
                        "changed sign condition",
                    )
                require(fs > 0, "invalid duration")
                selected.append(row)
        require(len(selected) == width, "missing lane")
        result[view] = selected
    return result


def exact(net, paths, sign, classes):
    """Broadcast space. Record rather than discard any unequal sets."""
    d = path.Space()
    roots = {}
    for view, rows in paths.items():
        signals = net.evaluate(d, sign, view == "bypass", width=len(rows))
        outcomes = []
        for j, row in enumerate(rows):
            trace, hops = net.trace(d, row, j, sign, signals)
            permitted, _ = masking.certificate(d, net, signals, trace, hops)
            outcomes.append((trace[1], trace[2], permitted))
        roots[view] = outcomes

    def populations(words):
        return [str(d.count(n)) for n in words]

    answer = []
    highs = []
    for j, (a, b) in enumerate(zip(roots["arithmetic"], roots["bypass"], strict=True)):
        paired = tuple(d.both(u, v) for u, v in zip(a, b, strict=True))
        width, mask = classes[j]
        desired = 1
        for k in range(width):
            xor = d.gate("^", d.a[k], d.b[k])
            desired = d.both(desired, xor if (mask >> k) & 1 else d.neg(xor))
        require(d.count(desired) == 1 << (64 - width), "wrong analytical size")
        if j % 32 == 31:
            highs.append(paired)
        answer.append(
            {
                "arithmetic": populations(a),
                "bypass": populations(b),
                "paired": populations(paired),
                "equal": a[0] == a[2] == paired[0] == paired[2] == desired
                and b[0] == b[2] == 1,
            }
        )
    return {
        "rows": answer,
        "bit31": populations(tuple(d.both(*col) for col in zip(*highs, strict=True))),
    }


def probe(net, width, sign, commands, *, policies=POLICIES):
    """Independent packed evaluation. Hold the selected gate pin at both values.

    For every other pin propagate its full interval through the Liberty
    expression, comparing both ends to the target. This is conservative
    for expressions with repeated variables.
    """
    bank = [q for policy in policies for q in commands[policy]["q"]]
    samples = sidepins.Simulation([(commands["a"], q[0]) for q in bank])
    valid = samples.full
    levels = {
        v: samples.solve(net, width, sign, v, bank=bank) for v in large.OBSERVATIONS
    }

    @lru_cache(None)
    def arc(view, cell, on, before, target):
        kind, out, ports = net.cells[cell]
        args = {k: levels[view](w) for k, w in ports.items() if k not in (out, on)}
        stable = valid
        for _, _, lo, hi in args.values():
            stable &= ~(lo ^ hi)
        masked = valid
        for flip in (0, 1):
            args[on] = samples.fixed(before ^ flip)
            _, _, lo, hi = samples.evaluate(expression(kind, out), args)
            masked &= lo if target ^ flip else ~hi
        return stable, masked

    def screen(view, pathrow):
        points = pathrow["source_path"]
        matched = stable = masked = valid
        for k in range(0, len(points), 2):
            a, b = points[k : k + 2]
            cell, on = b["pin"].split("/")
            value = sidepins.EDGES[b["sv_transition"]]
            net_name = net.pins[cell][on]
            driver = net.drivers[net_name]
            require(
                a["pin"] == driver + "/" + net.out[driver]
                and sidepins.EDGES[a["sv_transition"]] == value,
                "net or edge drift",
            )
            x, y, _, _ = levels[view](net_name)
            matched &= (x & ~y) if value else (y & ~x)
            if k + 2 >= len(points):
                continue
            following = points[k + 2]
            require(following["pin"] == cell + "/" + net.out[cell], "pin continuity")
            held, allowed = arc(
                view, cell, on, value, sidepins.EDGES[following["sv_transition"]]
            )
            stable &= held
            masked &= allowed
        require(not (matched & stable & ~masked), "unstable nesting")
        return matched, matched & stable, matched & masked

    def evaluate(rows, classes):
        result = []
        for j, (a, b) in enumerate(
            zip(*(rows[k] for k in large.OBSERVATIONS), strict=True)
        ):
            left = screen("arithmetic", a)
            right = screen("bypass", b)
            joint = [x & y for x, y in zip(left, right, strict=True)]
            predicted = samples.pack(
                int(cover.accepts(classes[j], commands["a"] ^ q[j // 32])) for q in bank
            )
            result.append([format(n, "x") for n in (predicted, *joint)])
        return result

    return evaluate


def run(groups, out, fetch=False, one=False):
    verify(fetch)
    study = trials()
    out.mkdir(exist_ok=True, parents=True)
    for group in groups:
        raw = timings(group, fetch)
        for mode in schedule.GROUPS[group]:
            doc, net, *_ = read_chip(group, mode, fetch)
            if group == "seven":
                holdout.bind(mode, doc)
            width = 32 * len(doc["methods"])
            graph = path.Network(net, width)
            plans = study[mode]["signs"]
            probes = {k: probe(graph, width, k, plan) for k, plan in plans.items()}
            for c in CORNERS:
                key = mode + "-" + c
                binary = raw[assay.PREFIX + key + ".json"]
                case = json.loads(binary)
                require(
                    case["mode"] == mode
                    and case["corner"] == c
                    and case["report_sha256"] == digest(formatted(doc))
                    and doc["net_sha256"] == digest(net),
                    "layout",
                )
                result = {}
                for sign, plan in plans.items():
                    rules = plan["classes"][c]
                    paths = paths_for(graph, doc["registers"], case, sign, rules, width)
                    samples = probes[sign](paths, rules)
                    record = {"scheduled": samples}
                    if group == "seven":
                        record["broadcast_space"] = exact(graph, paths, sign, rules)
                    result[sign] = record
                    print(
                        key,
                        sign,
                        "predicted inputs",
                        sum(int(s[0], 16).bit_count() for s in samples),
                        "cofactor mismatches",
                        sum(s[0] != s[3] for s in samples),
                        flush=True,
                    )
                report = {
                    "schema": "sv-signed-input-test-1",
                    "mode": mode,
                    "corner": c,
                    "net": digest(net),
                    "schedule": LOCK,
                    "physical": False,
                    "approved": False,
                    "data": digest(binary),
                    "electrical_exception": doc["electrical_exception"],
                    "results": result,
                }
                with (out / (key + "-replay.json")).open("xb") as f:
                    f.write(formatted(report))
                if one:
                    return


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--one", action="store_true")
    cli.add_argument("--out", type=Path, default=timing.REPORTS)
    cli.add_argument("groups", nargs="+", choices=tuple(schedule.GROUPS))
    args = cli.parse_args()
    try:
        run(**vars(args))
    except Exception as err:
        print(
            "::error title=Signed stimulus test::",
            type(err).__name__,
            " ".join(str(err).split())[-480:],
            flush=True,
        )
        raise
