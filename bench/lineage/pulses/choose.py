"""Recompute the full arithmetic population with phase-specific control periods."""

import argparse
from collections import Counter
import gzip
from io import BytesIO
import json

from characterization.library import verify
from manufacturing import monitor
from manufacturing.records import digest, formatted, require

from .. import physical
from ..period import model as m, replay, search
from . import controls

WORK = monitor.ROOT / "build/transition-control"
POLICIES = (*m.POLICIES, "executed")


def select(candidate, groups):
    """No earlier choice may be retuned under the new reference."""
    bit, word = candidate["flipped"], candidate["initial"]
    possible = [row for row in groups[bit] if row[0] & (1 << word)]
    if not possible:
        return None
    ((_, keys, limit),) = possible
    values = candidate["prediction"]
    return dict(
        candidate,
        control_paths=keys,
        control_fs=limit,
        prediction=m.record(values["period_fs"], limit, values["order"]),
    )


def walk(bucket, cache, control, lanes, bit, dev):
    for out in range(8):
        for mask, quad, t in search.tuples(lanes, cache, out):
            base = digest(mask.to_bytes(8192, "little"))
            bucket["original"].append(
                [out, bit, (mask & -mask).bit_length() - 1, mask.bit_count(), base, t]
            )
            assigned = 0
            splits = []
            for i, (subset, keys, ceiling) in enumerate(control[bit]):
                common = mask & subset
                if not common:
                    continue
                require(not assigned & common, "word has two reference classes")
                assigned |= common
                n = common.bit_count()
                word = (common & -common).bit_length() - 1
                bucket["counts"]["eligible"] += n
                bucket["counts"]["classes"] += 1
                splits.append([i, word, n, digest(common.to_bytes(8192, "little"))])
                for order in m.ORDERS:
                    values = m.gaps(t, ceiling, order)
                    for radius in m.RADII:
                        if values["common"] > 2000 * radius:
                            bucket["counts"][f"{order}_{radius}ps"] += n
                    rank = m.rank(values["common"], order, out, bit, word)
                    if bucket["best"] is None or rank > bucket["best"]:
                        best = search.proposal(
                            dev, lanes, quad, t, ceiling, order, out, bit, word
                        )
                        bucket["probe"] = dict(
                            best, control_fs=ceiling, control_paths=keys
                        )
                        bucket["best"] = rank
            bucket["counts"]["withheld"] += (mask ^ assigned).bit_count()
            bucket["splits"][str(out) + "_" + str(bit) + "_" + base] = splits


def prepare(fetch=False):
    verify()
    plans, inventories = replay.lock()
    after = monitor.validated()
    results = {}
    tables = {}
    for name, tasks in m.LAYOUTS.items():
        dev, delays, pins = search.source(name, after[name], fetch)
        plan = plans[name]
        require(plan["sdf_sha256"] == pins, "different timing source")
        groups, info = controls.audit(name, dev, delays)
        outcomes = {}
        for j, task in enumerate(tasks):
            keys = [task + "_" + arm for arm in m.ARMS]
            rows = {
                k: dict(counts=Counter(), original=[], splits={}, best=None, probe=None)
                for k in keys
            }
            first = j * 6 + 2
            cones = {l: dev.cone(l) for l in range(first, first + 6)}
            for bit in range(16):
                coef = physical.TRIALS[name].PAIR[j]
                cache = search.bank_routes(dev, cones, coef, bit, delays)
                for key, bucket in rows.items():
                    walk(
                        bucket,
                        cache,
                        groups,
                        plan["comparisons"][key]["lanes"],
                        bit,
                        dev,
                    )
            for key, bucket in rows.items():
                original = plan["comparisons"][key]
                count = bucket["counts"]
                require(
                    sorted(bucket["original"]) == inventories[key]["rows"]
                    and len(bucket["splits"]) == original["counts"]["classes"]
                    and count["eligible"] + count["withheld"]
                    == original["counts"]["eligible"],
                    "different arithmetic frame",
                )
                tables[key] = bucket["splits"]
                picks = {k: select(v, groups) for k, v in original["chosen"].items()}
                picks["executed"] = bucket["probe"]
                outcomes[key] = dict(
                    lanes=original["lanes"], counts=count, chosen=picks
                )
                print(
                    key,
                    dict(count),
                    [
                        None
                        if picks[k] is None
                        else picks[k]["prediction"]["gaps_fs"]["common"]
                        for k in POLICIES
                    ],
                    flush=True,
                )
        results[name] = dict(
            layout=plan["gds_sha256"], logic=info, comparisons=outcomes
        )
    raw = (
        json.dumps(
            tables, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
        + b"\n"
    )
    doc = dict(
        plan=controls.PLAN,
        baseline=replay.PREDICTIONS,
        layouts=results,
        partitions=digest(raw),
        physical=False,
        approved_for_submission=False,
        decision="HOLD",
    )
    return formatted(doc), raw


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    p.add_argument("--fetch", action="store_true")
    o = p.parse_args()
    payload, table = prepare(o.fetch)
    archive = BytesIO()
    with gzip.GzipFile(fileobj=archive, mode="wb", mtime=0) as stream:
        stream.write(table)
    root = controls.BASE if o.check else WORK
    root.mkdir(parents=True, exist_ok=True)
    f = root / "stimuli.json"
    g = root / "classes.json.gz"
    if not o.check:
        if not f.exists():
            with f.open("xb") as stream:
                stream.write(payload)
        if not g.exists():
            with g.open("xb") as stream:
                stream.write(archive.getvalue())
    require(
        f.read_bytes() == payload and gzip.decompress(g.read_bytes()) == table,
        "different control population",
    )
    print("Frozen", digest(payload), digest(table))


if __name__ == "__main__":
    main()
