"""Refine all, and only, the originally open one-percent stress decisions."""

import argparse
import gzip
import json
import math
from collections import Counter

from .. import direct
from ..paired.bounds import Network, match
from . import edges, traces
from .edges import HERE, MODES, SHIFT, SIDES, require, sha
from .resolve import expand
from .variant import Pair, R


def intervals(number):
    v = number * edges.UNIT
    return [math.floor(v), math.ceil(v)]


def networks(models):
    a, b = map(Network, models)
    match(a, b)
    n = len(a.names)
    fixed = [{}, {}]
    groups = list(direct.components(a.edges))
    lookup = {j + n: k for k, group in enumerate(groups) for j in group}
    islands = [[{}, {}] for _ in groups]
    for side, model in enumerate(models):
        for (i, j), w in expand(model).items():
            if j < n:
                fixed[side][i, j] = w
            else:
                require(i < n or lookup[i] == lookup[j], "disconnected mutual")
                islands[lookup[j]][side][i, j] = w
    keys = fixed[0].keys() | fixed[1].keys()
    delta = {k: fixed[0].get(k, 0) - fixed[1].get(k, 0) for k in sorted(keys)}
    delta = {k: w for k, w in delta.items() if w}
    pairs = [
        Pair.make([j + n for j in ids], left, right)
        for ids, (left, right) in zip(groups, islands, strict=True)
        if left != right
    ]
    return delta, pairs


def signed_fixed(delta, x, loser):
    source = x + [0]  # index -1 is ground
    return {
        (i, j): (1 - 2 * loser) * v * (source[i] - source[j]) ** 2
        for (i, j), v in delta.items()
    }


def process(data, nominal, row):
    delta, pairs = data
    lo, hi = row[:2]
    require(lo * hi > 0, "nominal tie")
    loser = int(hi < 0)
    a, b = nominal
    x = [int(y) - int(z) for z, y in zip(a, b, strict=True)]
    fixed = signed_fixed(delta, x, loser)
    support = sum(map(abs, fixed.values()))
    margin = sum(fixed.values())
    worst = margin - R * support
    witness = {k: int(g < 0) - int(g > 0) for k, g in fixed.items()}
    blocks = [p.compare(x, loser) for p in pairs]
    for p, b in zip(pairs, blocks, strict=True):
        require(witness.keys().isdisjoint(p.keys), "bad key")
        witness.update(zip(p.keys, b.witness.signs, strict=True))
    support += sum(b.support for b in blocks)
    margin += sum(b.nominal.value for b in blocks)
    t = [
        sum(b.nominal.loser_energy for b in blocks),
        sum(b.nominal.winner_energy for b in blocks),
    ]
    if loser:
        t.reverse()
    stats = [(1 - 2 * loser) * margin, support, *t]
    for v, l, h in zip(stats, row[::2], row[1::2], strict=True):
        require(l <= v * edges.UNIT <= h, "nominal polynomial mismatch")
    projection = worst + sum(b.projection for b in blocks)
    transferred = worst + sum(b.transfer for b in blocks)
    combined = worst + sum(max(b.projection, b.transfer) for b in blocks)
    corner = worst + sum(b.witness.value for b in blocks)
    cap = margin - R * support + R * R * t[1 - loser] / (1 - R)
    require(
        projection <= combined and transferred <= combined <= corner <= cap,
        "inconsistent interval",
    )
    require(
        projection == margin - R * support - R * R * t[loser] / (1 - R),
        "unpaired projection",
    )
    best = combined
    tightened = 0
    if combined <= 0 <= corner:
        choices = []
        for p, b in zip(pairs, blocks, strict=True):
            new = p.transfer(loser, b.witness)
            old = max(b.projection, b.transfer)
            require(new <= b.witness.value, "invalid centered lower bound")
            choices.append(max(new, old))
            tightened += int(new > old)
        best = worst + sum(choices)
    require(combined <= best <= corner, "no feasible interval")
    bands = {
        "nominal": margin,
        "support": support,
        "projection": projection,
        "transfer": transferred,
        "intersection_by_component": combined,
        "lower": best,
        "feasible": corner,
        "gradient_upper": cap,
    }
    entry = {k: intervals(v) for k, v in bands.items()}
    decision = (
        "stable"
        if entry["lower"][0] > 0
        else "reversible"
        if entry["feasible"][1] < 0
        else "open"
    )
    return {
        "label": decision,
        "nominal_loser": SIDES[loser],
        "bands": entry,
        "recentered": combined <= 0 <= corner,
        "improved_components": tightened,
        "perturbation": "".join(
            {-1: "-", 0: "0", 1: "+"}[witness[k]] for k in sorted(witness)
        ),
    }


def study(mode):
    sig = traces.read(mode)
    raw = gzip.decompress((SHIFT / mode / "projected.json.gz").read_bytes())
    require(sha(raw) == sig["projection"], "graph changed")
    doc = json.loads(raw)
    networks_by_side = [doc["cases"][k]["model"] for k in SIDES]
    require(
        len(networks_by_side[0]["sources"])
        == len(sig["signals"][str(sig["order"][0])][0]),
        "trace order",
    )
    data = networks(networks_by_side)
    delta, components = data
    keys = sorted([*delta, *(k for p in components for k in p.keys)])
    index = sha(json.dumps(keys, separators=(",", ":")).encode())
    response = json.loads((HERE / (mode + "-response.json")).read_bytes())
    require(
        index == response["inputs"]["endpoints"]
        and len(keys) == response["inputs"]["keys"],
        "key ordering",
    )
    raw = gzip.decompress((HERE / (mode + "-bounds.bin.gz")).read_bytes())
    require(sha(raw) == traces.EXPECTED[mode], "different stress bounds")
    entries = {}
    for w in sig["order"]:
        row = edges.OUT.unpack_from(raw, w * edges.OUT.size)
        result = process(data, sig["signals"][str(w)], row)
        b = result["bands"]
        print(
            mode,
            w,
            b["transfer"][0],
            b["lower"][0],
            b["feasible"][1],
            result["label"],
            flush=True,
        )
        entries[str(w)] = result
    labels = Counter(r["label"] for r in entries.values())
    return {
        "revision": traces.REFINE,
        "rules": traces.RULES,
        "assignment": mode,
        "nominal": response["digest"],
        "projection": sig["projection"],
        "signals": sha((HERE / (mode + "-signals.json")).read_bytes()),
        "ppb": 10000000,
        "units_per_fF": edges.STEP,
        "measurements": 0,
        "approved": False,
        "decision": "HOLD",
        "key_sha256": index,
        "components": len(components),
        "edges": len(keys),
        "counts": {s: labels[s] for s in ("open", "stable", "reversible")},
        "recentered": sum(i["recentered"] for i in entries.values()),
        "cases": entries,
    }


def run(mode, keep):
    path = HERE / (mode + "-refined.json")
    record = study(mode)
    if keep:
        with path.open("x") as f:
            f.write(json.dumps(record, sort_keys=True, indent=2) + "\n")
    require(json.loads(path.read_bytes()) == record, "changed response")
    print(
        mode, record["counts"], record["recentered"], sha(path.read_bytes()), flush=True
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=MODES)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    for mode in (args.mode,) if args.mode else MODES:
        run(mode, args.record)
