"""Partition every changing word on a single flip by its unique stable path."""

from collections import defaultdict
from itertools import combinations

from benchmark.product.sources import need, sha
from benchmark.product.truth import MASK
from characterization.paired.search import PathRecord, describe

from . import device, integrated, pairs

COMPARISONS = tuple(combinations(range(3), 2))


def labels():
    import json

    return [r["label"] for r in json.loads(device.BINDING.read_bytes())["methods"]]


def banks(i):
    return (i, 5 - i)


def exact(word, values, bit, launch):
    target = word.ends[bit]
    c = word.c
    records = []

    def trace(w, polarity, keep, suffix):
        if not keep:
            return
        before, after, _ = values[w]
        need(
            (before ^ after) & keep == keep and before & keep == polarity * keep,
            "contradictory polarity",
        )
        name = c.drivers.get(w)
        need(name is not None, "non-register launch")
        if name in c.flops:
            need(w == word.current[launch] and suffix, "unrecognized switching input")
            records.append(PathRecord(keep, suffix[-1][3], name, suffix))
            return
        occupied = 0
        for p, x in c.ins[name].items():
            a, b, _ = values[x]
            mask = keep & (a ^ b)
            if not mask:
                continue
            for k, other in c.ins[name].items():
                if k != p:
                    mask &= values[other][2]
            need(not mask & occupied, "multiple stable chains")
            occupied |= mask
            for edge, group in enumerate([b, a]):
                if mask & group:
                    trace(x, edge, mask & group, ((name, p, edge, polarity),) + suffix)

    start, finish, _ = values[target]
    all_changes = start ^ finish
    trace(target, 0, finish & all_changes, ())
    trace(target, 1, start & all_changes, ())
    accepted = 0
    distinct = set()
    for path in records:
        need(not path.mask & accepted and path.hops not in distinct, "class overlap")
        accepted |= path.mask
        distinct.add(path.hops)
    need(accepted & all_changes == accepted, "non-changing word")
    return all_changes, accepted, records


def describe_one(word, bit, launch, values, path, u, timing=None):
    cap = word.c.reg[16 * word.i + bit]
    record = describe(word.c.io, word.i, bit, u, (path, timing, cap, values))
    record.update(launch=launch, bit=bit)
    return record


def windows(circuit):
    for launch in integrated.BITS:
        data = [w.changes(launch) for w in circuit.words]
        for bit in integrated.BITS:
            groups = [
                exact(w, v, bit, launch)
                for w, v in zip(circuit.words, data, strict=True)
            ]
            n = groups[0][0]
            need(
                all(group[0] == n for group in groups), "inequivalent data transitions"
            )
            records = [g[2] for g in groups]
            mask = [g[1] for g in groups]
            compatible = {k: mask[k] & mask[5 - k] for k in range(3)}
            overlap = {(a, b): compatible[a] & compatible[b] for a, b in COMPARISONS}
            six = compatible[0] & compatible[1] & compatible[2]
            yield launch, bit, data, n, records, mask, overlap, six


def census():
    return defaultdict(int)


def totals(summary, changes, masks, overlap, six, records):
    summary["positions"] += 1
    summary["changes"] += changes.bit_count()
    for i, bits in enumerate(masks):
        summary["bank" + str(i)] += bits.bit_count()
        summary["paths" + str(i)] += len(records[i])
    for (i, j), v in overlap.items():
        summary[f"both{i}{j}"] += v.bit_count()
    summary["all"] += six.bit_count()
    summary["available"] += int(bool(six))
    return summary


def partition(circuit, callback=None):
    counters = census()
    rows = []
    for launch, bit, data, n, records, masks, overlap, six in windows(circuit):
        totals(counters, n, masks, overlap, six, records)
        brief = totals(census(), n, masks, overlap, six, records)
        v = brief.pop("positions")
        need(v == 1, "count")
        rows.append(
            {
                "launch": launch,
                "bit": bit,
                **brief,
                "support": sha(
                    b"".join(x.to_bytes(8192, "little") for x in (n, *masks))
                ),
            }
        )
        if callback:
            callback(launch, bit, data, records, overlap)
    need(counters["positions"] == 256 and len(rows) == 256, "coverage")
    return {
        "labels": labels(),
        "population": 16 * 16 * 65536,
        "counts": dict(counters),
        "rows": rows,
    }


def locate(bits, n):
    """Select the zero-based n-th member of a sorted set bit population."""
    need(type(n) is int and 0 <= n < bits.bit_count() and 0 <= bits <= MASK, "rank")
    lower, step = 0, 32768
    while step:
        k = (bits & ((1 << step) - 1)).bit_count()
        if k <= n:
            n -= k
            lower += step
            bits >>= step
        step >>= 1
    need(n == 0 and bits & 1, "select")
    return lower


def draw(label, choices, limit=8):
    total = sum(bits.bit_count() for _, _, bits in choices)
    taken = set()
    counter = 0
    samples = []
    while len(samples) < min(limit, total):
        h = sha(("mask-reference|" + label + "|" + str(counter)).encode("ascii"))
        counter += 1
        idx = int(h, 16) % total
        if idx in taken:
            continue
        taken.add(idx)
        residual = idx
        for launch, out, bits in choices:
            if residual < bits.bit_count():
                u = locate(bits, residual)
                samples.append(
                    {
                        "counter": counter - 1,
                        "rank": idx,
                        "launch": launch,
                        "bit": out,
                        **pairs.answer(u, u ^ (1 << launch)),
                    }
                )
                break
            residual -= bits.bit_count()
    return samples
