"""Select previously untested commands and freeze predictions on the two mixed layouts."""

import argparse
import gzip
import json
import random
from collections import Counter
from fractions import Fraction
from itertools import batched, pairwise
from pathlib import Path

from asic.census import fit, forecast
from asic.mixed import delivery, design, graph, transfer
from asic.mixed.design import digest, formatted, require, write
from asic.product import escaped
from characterization.paired.search import PathRecord, score
from manufacturing.comparison import CORNERS

HERE = Path(__file__).resolve().parent
PLAN = "1cc955ffc09be3a9575394554a7d4b38255daa3f1389f20f52e1907a29aeb3d3"
BOOK = HERE / "sealed.json.gz"
INDEX = HERE / "summary.json"
PIN = "b5b5379acf93f09c0513d0e947086268c8cf7e0d6ca17f2c83ac3c4657692714"
POLICIES = ("midpoint", "corrected", "interval")
FAMILIES = ("product", "filter")
MODES = design.MODES
SEEDS = {"product": 48607, "filter": 48608}
RANDOM = 128
STRESS = 32


def multiply(x):
    return (x >> 8) * (x & 255)


def stimulus(which, index):
    require(which in FAMILIES, "family")
    n = 16 if which == "product" else 8
    require(type(index) is int and 0 <= index < (1 << n) * n * n, "triple index")
    value, bit = divmod(index, n)
    u, launch = divmod(value, n)
    v = u ^ (1 << launch)
    p = q = [0, 0, 0]
    mask = a = 0
    if which == "product":
        mask = multiply(u) ^ v
        p = [u, v, multiply(v) ^ mask]
    else:
        a = (v - 45 * u) * pow(37, -1, 256) % 256
        q = [u, v, (37 * a + 45 * v) % 256]
    return {
        "A": a,
        "mask": mask,
        "product": p,
        "filter": q,
        which + "_bit": bit,
        which + "_launch": launch,
    }


def distinct(which):
    w = 16 if which == "product" else 8
    size = (1 << w) * w * w
    rng = random.Random(SEEDS[which])
    history = set()
    while len(history) < min(65536, size):
        r = rng.randrange(size)
        if r not in history:
            history.add(r)
            yield r


def eligible(family, row, previous):
    u, v, z = row[family]
    if not (v ^ z) >> row[family + "_bit"] & 1:
        return "still"
    if (u, row[family + "_launch"]) in previous:
        return "previous_launch"
    return None


def signed_path(path, network, tables):
    # Each segment runs from a driver to the next pin. A zero before
    # the launch means a rising edge. Use the receiver input and the next
    # driving cell to bind every SDF hop independently.
    steps = path["path"]
    launch = path["launch_q"].removesuffix("/Q")
    capture = path["capture_d"].removesuffix("/D")
    hops = []
    require(steps[0][2] == launch + "/Q" and steps[-1][3] == capture + "/D", "endpoint")
    for x, y in pairwise(steps):
        name, pin = x[3].rsplit("/", 1)
        require(
            y[2] == name + "/" + network.output(name)
            and network.ins[name][pin] == x[0]
            and network.outputs[name] == y[0],
            "wrong net",
        )
        hops.append((name, pin, x[1], y[1]))
    trace = PathRecord(1, steps[-1][1], launch, tuple(hops))
    return {k: score(view, trace, capture) for k, view in tables.items()}


def lanes(mode, family):
    return [k for group in transfer.organize(mode, family) for k in group]


def setup(mode, fetch):
    reference = delivery.record(mode, fetch)
    meta, src = reference[:2]
    old = json.loads((design.HERE / "records" / mode / "result.json").read_bytes())
    require(
        meta == old["release"]
        and not meta["physical"]
        and not meta["approved_for_submission"],
        "unmatched assignment",
    )
    net = graph.Network(src.decode())
    net.io.source = net.drivers
    tables = escaped.tables(net, reference)
    ctrl = {k: old["timing"][k]["control_fs"] for k in CORNERS}
    prior = {v["script"] for v in old["study"]["queries"].values()}
    require(prior and min(ctrl.values()) > 0, "missing historical evidence")
    header = {
        "gds": meta["gds_sha256"],
        "netlist": meta["netlist"],
        "prior": digest(formatted(old)),
        "controls": ctrl,
        "sdf": meta["sdf_sha256"],
    }
    return (net, tables, prior), header


def method(entry, policy, paths, controls, weights):
    periods = []
    caps = []
    for mode in MODES:
        for corner in CORNERS:
            values = []
            for name in entry[mode]:
                arc = paths[mode][name]["timing"][corner]
                values.append(fit.estimates(arc, weights[corner])[policy])
            periods.append(values)
            caps.append(controls[mode]["controls"][corner])
    margins = fit.margins(periods, caps)
    a, b = margins["leads"]
    clipped = [min(v, margins["headroom"]) for v in (a, b)]
    lead = int(b > a)
    require(
        clipped[lead] == max(clipped) == margins["score"]
        and margins["winner"] == int(clipped[1] > clipped[0]),
        "control binding",
    )
    return {
        **margins,
        "lead": lead,
        "tie": clipped[0] == clipped[1],
        "last": int(clipped[1] >= clipped[0]),
    }


def sign(mode, record, a):
    return {k: digest(transfer.directed(record, k, a).encode()) for k in CORNERS}


def assemble(family, inputs, context, weights):
    previous = {(r[family][0], r[family + "_launch"]) for r in design.population()}
    accepted = []
    log = Counter()
    registry = {m: {} for m in MODES}
    ids = {m: set() for m in MODES}
    finished = False
    for indices in batched(distinct(family), 4096):
        pool = [stimulus(family, i) for i in indices]
        states = {m: inputs[m][0].values(pool) for m in MODES}
        for pos, (n, row) in enumerate(zip(indices, pool, strict=True)):
            log["drawn"] += 1
            why = eligible(family, row, previous)
            if why:
                log[why] += 1
                continue
            rows = {
                m: [
                    inputs[m][0].directed(states[m], row, pos, l)
                    for l in lanes(m, family)
                ]
                for m in MODES
            }
            if any(t["status"] != "stable" for block in rows.values() for t in block):
                log["unresolved_side"] += 1
                continue
            hashes = {m: [sign(m, q, row["A"]) for q in rows[m]] for m in MODES}
            if any(
                inputs[m][2].intersection(h.values()) for m in MODES for h in hashes[m]
            ):
                log["reused_script"] += 1
                continue
            log["supported"] += 1
            selected = {}
            here = {m: {} for m in MODES}
            for m in MODES:
                keys = []
                for rec, meta in zip(rows[m], hashes[m], strict=True):
                    signature = digest(formatted([rec, meta]))
                    path = {
                        **rec,
                        "scripts": meta,
                        "timing": signed_path(rec, *inputs[m][:2]),
                    }
                    keys.append(signature)
                    here[m][signature] = path
                require(len(set(keys)) == 4, "collapsed copies")
                selected[m] = keys
            estimate = {
                e: method(selected, e, here, context, weights) for e in POLICIES
            }
            mid = estimate["midpoint"]
            group = "random" if log["random"] < RANDOM else "stress"
            if group == "random" or mid["winner"] != mid["lead"]:
                key = f"{family}-{n:08d}"
                accepted.append(
                    {
                        "id": key,
                        "family": family,
                        "group": group,
                        "candidate": n,
                        "position": log["drawn"],
                        "command": row,
                        "paths": selected,
                        "forecast": estimate,
                    }
                )
                log[group] += 1
                for m in MODES:
                    for sig, record in here[m].items():
                        require(
                            registry[m].setdefault(sig, record) == record,
                            "inconsistent signals",
                        )
                        ids[m].update(record["scripts"].values())
            if log["stress"] == STRESS or log["supported"] == 1024:
                finished = True
                break
        print(family, dict(log), flush=True)
        if finished:
            break
    require(
        log["drawn"]
        == sum(
            log[k]
            for k in (
                "still",
                "previous_launch",
                "unresolved_side",
                "reused_script",
                "supported",
            )
        ),
        "nonexhaustive reason counts",
    )
    summary = {
        "counts": dict(log),
        "scripts": {k: len(v) for k, v in ids.items()},
        "ids": [v["id"] for v in accepted],
    }
    return accepted, registry, summary


def generate(fetch=False):
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "plan changed")
    inputs = {}
    context = {}
    for mode in MODES:
        inputs[mode], context[mode] = setup(mode, fetch)
    trained = forecast.read()["summary"]
    weights = {k: list(map(Fraction, v)) for k, v in trained["weights"].items()}
    paths = {m: {} for m in MODES}
    cases = []
    grids = {}
    for family in FAMILIES:
        values, items, grids[family] = assemble(family, inputs, context, weights)
        cases.extend(values)
        for mode in MODES:
            require(
                not paths[mode].keys() & items[mode].keys(),
                "reused signal across families",
            )
            paths[mode].update(items[mode])
    total = sum(
        len({h for p in records.values() for h in p["scripts"].values()})
        for records in paths.values()
    )
    summary = {
        "schema": "sv-control-order-1",
        "evidence": "prediction",
        "physical": False,
        "approved": False,
        "plan": PLAN,
        "panel": design.PIN,
        "training": forecast.PIN,
        "inputs": context,
        "grids": grids,
        "cases": len(cases),
        "unique_calls": total,
    }
    return {"summary": summary, "cases": cases, "paths": paths}


def encoded(data):
    return (
        json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
    ).encode()


def read():
    b = gzip.decompress(BOOK.read_bytes())
    require(PIN == digest(b), "registration")
    x = json.loads(b)
    header = x["summary"]
    require(
        header["plan"] == PLAN == digest((HERE / "plan.md").read_bytes())
        and header["panel"] == design.PIN
        and header["training"] == forecast.PIN
        and header["physical"] is header["approved"] is False
        and INDEX.read_bytes() == formatted(header),
        "prediction drift",
    )
    return x


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("issue", "raw", "fetch"):
        p.add_argument("--" + arg, action="store_true")
    args = p.parse_args()
    if args.issue:
        require(PIN is None, "closed register")
        doc = generate(args.fetch)
        blob = encoded(doc)
        write(BOOK, gzip.compress(blob, mtime=0))
        write(INDEX, formatted(doc["summary"]))
        print("INDEX", digest(blob))
    else:
        doc = read()
        if args.raw or args.fetch:
            require(
                encoded(doc) == encoded(generate(args.fetch)), "different population"
            )
        print(doc["summary"]["cases"], doc["summary"]["unique_calls"])
