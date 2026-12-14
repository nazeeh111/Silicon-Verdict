"""Enumerate paired, single-operand transitions and freeze four probe policies."""

import argparse
from collections import Counter
from gzip import GzipFile
from io import BytesIO
import json
import random

from characterization.exercise.model import Net, vector
from characterization.library import verify
from characterization.paired import search
from manufacturing import monitor
from manufacturing.records import digest, formatted, require, TOP
from transitions import DelayTables, SDF, score
from ...study import BANKS
from .. import physical, screen, stimuli
from . import model as m

CENSUS = {"calibration": (6145, 9307, 800, 800), "later": (6144, 9406, 800, 800)}
WORK = monitor.ROOT / "build/period"


class Delays(DelayTables):
    def __init__(self, source, device, layout):
        self.read_tables(source.decode(), search.View(device), CENSUS[layout])


def source(layout, record, fetch):
    ref, files = monitor.inspect(layout, fetch)
    require(
        all(v == record[k] for k, v in ref.items())
        and record["transition"]["registers"] == 400
        and tuple(record["tasks"]) == m.LAYOUTS[layout],
        "incorrect input layout",
    )
    net = files["submission/" + TOP + ".v"]
    require(digest(net) == record["netlist_sha256"], "changed netlist")
    dev = Net(net, 400)
    corners = {
        c: files[f"final/sdf/nom_{name}/{TOP}__nom_{name}.sdf"]
        for c, (name, _) in SDF.items()
    }
    delays = {c: Delays(blob, dev, layout) for c, blob in corners.items()}
    pins = {c: digest(blob) for c, blob in corners.items()}
    return dev, delays, pins


def bank_routes(dev, cones, coefficients, bit, delays):
    inputs = stimuli.Inputs(bit, coefficients)
    cache = {}
    for lane, cone in cones.items():
        for output, (states, paths, changed) in enumerate(
            search.trace(dev, cone, lane, bit, stimulus=inputs)
        ):
            flop = dev.source[f"lane_{lane}.sampled[{output}]"]
            eligible = []
            for p in paths:
                times = {c: score(t, p, flop) for c, t in delays.items()}
                eligible.append((p, times, flop, states))
            cache[lane, output] = (eligible, changed)
    return cache


def tuples(lanes, cache, out):
    paths, changes = zip(*(cache[lane, out] for lane in lanes), strict=True)
    require(len(set(changes)) == 1, "not settled equivalent")
    used = 0
    for mask, instances in search.groups(paths):
        require(
            mask and not mask & used and mask & changes[0] == mask,
            "different routing masks",
        )
        used |= mask
        bounds = {
            c: [
                [v * 1000 for v in timing[c]["period_ps"]]
                for p, timing, flop, states in instances
            ]
            for c in m.CORNERS
        }
        yield mask, instances, bounds


def proposal(dev, lanes, quad, bounds, controls, direction, out, bit, word):
    new = word ^ (1 << bit)
    probes = [
        search.describe(dev, lane, out, word, item)
        for lane, item in zip(lanes, quad, strict=True)
    ]
    return {
        "output": out,
        "flipped": bit,
        "initial": word,
        "stimulus": vector((word, new)),
        "paths": probes,
        "prediction": m.record(bounds, controls, direction),
    }


def bucket(seed):
    return {
        "counts": Counter(),
        "catalog": [],
        "masks": {},
        "best": {},
        "probes": {},
        "seed": seed,
    }


def census(group, dev, lanes, cache, controls, out, bit):
    used = 0
    counts = group["counts"]
    counts["changing"] += cache[lanes[0], out][1].bit_count()
    for mask, quad, bounds in tuples(lanes, cache, out):
        used |= mask
        n = mask.bit_count()
        counts["eligible"] += n
        counts["classes"] += 1
        word = (mask & -mask).bit_length() - 1
        group["catalog"].append(
            [out, bit, word, n, digest(mask.to_bytes(8192, "little")), bounds]
        )
        for order in m.ORDERS:
            gaps = m.gaps(bounds, controls, order)
            for policy in m.POLICIES[:3]:
                metric = gaps[policy]
                if metric > 50_000:
                    counts[policy + "_" + order] += n
                key = m.rank(metric, order, out, bit, word)
                top = group["best"]
                if policy not in top or top[policy] < key:
                    top[policy] = key
                    group["probes"][policy] = proposal(
                        dev, lanes, quad, bounds, controls, order, out, bit, word
                    )
    require((out, bit) not in group["masks"], "repeated probe")
    group["masks"][out, bit] = used


def uniform(group, dev, lanes, cones, coefficients, controls, delays):
    index = pick = random.Random(group["seed"]).randrange(group["counts"]["eligible"])
    for (out, bit), mask in sorted(group["masks"].items()):
        if index >= mask.bit_count():
            index -= mask.bit_count()
            continue
        word = m.pick(mask, index)
        cache = bank_routes(dev, cones, coefficients, bit, delays)
        ((_, quad, bounds),) = [
            row for row in tuples(lanes, cache, out) if row[0] & (1 << word)
        ]
        order = max(m.ORDERS, key=lambda v: m.gaps(bounds, controls, v)["common"])
        group["probes"]["uniform"] = proposal(
            dev, lanes, quad, bounds, controls, order, out, bit, word
        )
        return pick
    raise ValueError("rank not reached")


def run(layout, record, fetch):
    dev, delays, pins = source(layout, record, fetch)
    limits = {
        c: screen.fs(record["timing"][c]["held"]["control_ps"]) for c in m.CORNERS
    }
    summary = {
        "gds_sha256": record["gds_sha256"],
        "netlist_sha256": record["netlist_sha256"],
        "controls_fs": limits,
        "sdf_sha256": pins,
        "comparisons": {},
    }
    inventories = {}
    for j, (task, bank) in enumerate(zip(m.LAYOUTS[layout], BANKS, strict=True)):
        coef = physical.TRIALS[layout].PAIR[j]
        groups = {
            arm: bucket(774020 + 4 * list(m.LAYOUTS).index(layout) + 2 * j + a)
            for a, arm in enumerate(m.ARMS)
        }
        lanes = {arm: bank[0] + bank[i + 1] for i, arm in enumerate(m.ARMS)}
        cones = {lane: dev.cone(lane) for pair in bank for lane in pair}
        for bit in range(16):
            cache = bank_routes(dev, cones, coef, bit, delays)
            for arm, g in groups.items():
                for out in range(8):
                    census(g, dev, lanes[arm], cache, limits, out, bit)
        for arm, g in groups.items():
            count = g["counts"]
            index = (
                uniform(g, dev, lanes[arm], cones, coef, limits, delays)
                if count["eligible"]
                else None
            )
            require(
                len(g["masks"]) == 128
                and sum(v.bit_count() for v in g["masks"].values()) == count["eligible"]
                and 0 <= count["eligible"] <= count["changing"] <= 8388608
                and len(g["probes"]) == (4 if index is not None else 0),
                "missing alternatives",
            )
            key = task + "_" + arm
            inventories[key] = {
                "rows": sorted(g["catalog"]),
                "masks": [format(v, "016384x") for k, v in sorted(g["masks"].items())],
            }
            summary["comparisons"][key] = {
                "lanes": lanes[arm],
                "seed": g["seed"],
                "draw": index,
                "counts": count,
                "chosen": g["probes"],
            }
            print(
                key,
                count["changing"],
                count["eligible"],
                count["classes"],
                {
                    k: p["prediction"]["gaps_fs"]["common"]
                    for k, p in g["probes"].items()
                },
                flush=True,
            )
    return summary, inventories


def prepare(fetch, output):
    require(digest((m.ROOT / "plan.md").read_bytes()) == m.PLAN, "plan changed")
    records = monitor.validated()
    verify()
    summary = {
        "plan": m.PLAN,
        "physical": False,
        "approved_for_submission": False,
        "stage": "sdf_selection",
        "static_manifest": monitor.PIN,
        "layouts": {},
    }
    catalog = {}
    for layout in m.LAYOUTS:
        summary["layouts"][layout], cat = run(layout, records[layout], fetch)
        catalog.update(cat)
    raw = (
        json.dumps(catalog, separators=(",", ":"), sort_keys=True, allow_nan=False)
        + "\n"
    ).encode()
    summary["census_sha256"] = digest(raw)
    archive = BytesIO()
    with GzipFile(fileobj=archive, mode="wb", mtime=0) as stream:
        stream.write(raw)
    output.mkdir(parents=True, exist_ok=True)
    for name, payload in [
        ("census.json.gz", archive.getvalue()),
        ("selection.json", formatted(summary)),
    ]:
        path = output / name
        if path.is_file():
            if name.endswith(".gz"):
                with GzipFile(path, "rb") as f:
                    require(f.read() == raw, "different path census")
            else:
                require(path.read_bytes() == payload, "changed forecast")
        else:
            with path.open("xb") as f:
                f.write(payload)
        print(name, digest(path.read_bytes()), path.stat().st_size, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    if args.check:
        require(
            all(
                (m.ROOT / name).is_file()
                for name in ("selection.json", "census.json.gz")
            ),
            "no freeze",
        )
    prepare(args.fetch, m.ROOT if args.check else WORK)
