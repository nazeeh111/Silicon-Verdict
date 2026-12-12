"""Exact shared diagnostic suites, separate from all frozen physical predictions."""

import argparse
from collections import defaultdict
from functools import lru_cache
from itertools import combinations

from manufacturing.records import formatted

from .analyze import export
from .gates import execute
from .model import BITS, FULL, Stimulus, masks, reference, vector
from .polarity import mounts, require, sha, verify
from .supplement import load_paths, read_tables, verify_witnesses
from .unrestricted import DIGEST


def indices(mask):
    while mask:
        b = mask & -mask
        yield b.bit_length() - 1
        mask ^= b


class Changes(Stimulus):
    """All initial words, with the specified simultaneous launch inversions."""

    mask = FULL

    def __init__(self, delta):
        self.delta = delta
        self.old = BITS
        self.new = [x ^ FULL if delta >> i & 1 else x for i, x in enumerate(BITS)]
        self.oracles = {}

    def answers(self, kind):
        from transitions import flip

        if kind not in self.oracles:
            before = reference(kind)
            after = before
            for i in indices(self.delta):
                after = [flip(v, i) for v in after]
            self.oracles[kind] = before, after
        return self.oracles[kind]


def cells_by_coverage(support):
    # Each member set contains initial words with exactly the same coverage.
    parts = {0: FULL}
    for j, words in support:
        if not words:
            continue
        nxt = {}
        for code, members in parts.items():
            subset = members & words
            if subset:
                nxt[code | (1 << j)] = subset
            if members != subset:
                nxt[code] = members ^ subset
        parts = nxt
    require(sum(m.bit_count() for m in parts.values()) == 65536, "partition loss")
    return parts


def enumerate_groups(rows, devices, targets):
    source_bits = sorted({item[2]["launch"] for item in targets})
    require(source_bits == [0, 1, 8, 9], "source set changed")
    partitions = []
    single = {}
    full = {}
    groups = defaultdict(list)
    for j, (key, lane, desc) in enumerate(targets):
        groups[key, lane].append((j, desc))
    cones = {k: devices[k[0]][1].cone(k[1]) for k in groups}
    require(
        all(
            not w.startswith(("a0[", "b0[")) for cone in cones.values() for w in cone[0]
        ),
        "first-word storage would invalidate reduction",
    )
    for n in range(1, len(source_bits) + 1):
        for bits in combinations(source_bits, n):
            delta = sum(1 << i for i in bits)
            stimulus = Changes(delta)
            witnesses = []
            for (key, lane), paths in groups.items():
                selected = [(j, d) for j, d in paths if d["launch"] in bits]
                if not selected:
                    continue
                net = devices[key][1]
                values = net.evaluate(lane, cones[key, lane], stimulus)
                for j, desc in selected:
                    cover = masks(values, desc, FULL)[2]
                    if n == 1:
                        require(
                            cover.bit_count() == int(rows[j]["single_robust"]),
                            "mismatched single count",
                        )
                        low = (cover & -cover).bit_length() - 1
                        require(
                            bytes(vector((low, low ^ delta))).hex()
                            == rows[j]["single_witness"],
                            "first single witness",
                        )
                    witnesses.append((j, cover))
            classes = cells_by_coverage(witnesses)
            payload = []
            for mask, set_of_words in sorted(classes.items()):
                first = (set_of_words & -set_of_words).bit_length() - 1
                pair = (first, first ^ delta)
                payload.append([str(mask), set_of_words.bit_count(), first])
                if mask:
                    full[mask] = min(full.get(mask, pair), pair)
                    if n == 1:
                        single[mask] = min(single.get(mask, pair), pair)
            partitions.append(
                {
                    "changes": bits,
                    "classes_including_empty": len(classes),
                    "counts_and_minima_sha256": sha(formatted(payload)),
                }
            )
    return single, full, partitions


def maxima(table, scope):
    # Supersets cost exactly one trial as well. Keep one canonical representative.
    options = {}
    for coverage, pair in table.items():
        key = coverage & scope
        if key:
            options[key] = min(options.get(key, pair), pair)
    out = {}
    for mask in sorted(options, key=lambda m: (-m.bit_count(), m)):
        if all(mask & ~other for other in out):
            out[mask] = options[mask]
    return out


def minimize(table, scope):
    require(scope > 0, "empty diagnostic scope")
    keep = maxima(table, scope)
    options = {j: tuple(m for m in keep if m >> j & 1) for j in indices(scope)}
    require(all(options.values()), "no cover exists")

    @lru_cache(None)
    def visit(remaining):
        if not remaining:
            return ()
        j = min(indices(remaining), key=lambda i: len(options[i]))
        candidates = (
            tuple(sorted((keep[m],) + visit(remaining & ~m))) for m in options[j]
        )
        return min(candidates, key=lambda s: (len(s), s))

    optimum = visit(scope)
    # Optional separate lower certificate. Two incompatible requirements
    # cannot share a trial, even with simultaneous operand changes.
    incompatible = {}
    for i in indices(scope):
        mask = scope
        for m in options[i]:
            mask &= ~m
        incompatible[i] = mask

    def clique(mask, k):
        if not k:
            return []
        while mask.bit_count() >= k:
            i = max(indices(mask), key=lambda j: (incompatible[j] & mask).bit_count())
            mask &= ~(1 << i)
            rest = clique(mask & incompatible[i], k - 1)
            if rest is not None:
                return [i] + rest
        return None

    packing = clique(scope, len(optimum))
    if packing is not None:
        block = sum(1 << i for i in packing)
        require(
            all((x & block).bit_count() <= 1 for x in table),
            "invalid lower certificate",
        )
    return optimum, {
        "minimum": len(optimum),
        "maximal_cover_sets": len(keep),
        "states_evaluated": visit.cache_info().currsize,
        "incompatible_indices": packing,
    }


def search(args):
    verify()
    records, signed = mounts(args.fetch)
    missing, summary, all_rows = read_tables()
    rows = [
        x
        for x in all_rows
        if x["limiting"] == "1"
        and x["single_witness"]
        and not summary[x["layout"]]["faults"]
    ]
    require(len(rows) == 77 and len(missing) == 20, "unexpected exercise population")
    gaps = sum(1 << i for i, r in enumerate(rows) if not r["common_witness"])
    require(
        [r for r in rows if not r["common_witness"]] == missing, "changed omissions"
    )
    devices, targets = load_paths(rows, records, signed)
    restricted, full, parts = enumerate_groups(rows, devices, targets)
    output = {
        "domain": "digital_smoke_test_only",
        "hardware": False,
        "authorization": False,
        "paths_sha256": DIGEST,
        "represented_transitions": len(parts) * 65536,
        "partitions": parts,
        "targets": [
            {k: r[k] for k in ["layout", "corner", "lane", "output_bit", "endpoint"]}
            for r in rows
        ],
        "supplemental_indices": list(indices(gaps)),
    }
    tests = {k: defaultdict(dict) for k in devices}
    for label, table in (("one_bit", restricted), ("any_pair", full)):
        for name, scope in (("diagnostic", (1 << len(rows)) - 1), ("supplement", gaps)):
            slots, result = minimize(table, scope)
            chosen = list(indices(scope))
            claims = [targets[i] for i in chosen]
            assignment = verify_witnesses(devices, claims, slots)
            if name == "supplement":
                require(len(slots) == 4, "disagreement with two-engine minimum")
            for i, covered in zip(chosen, assignment, strict=True):
                k, _, desc = targets[i]
                for t in covered:
                    tests[k][slots[t]][i] = desc
            result.update(
                hex=[bytes(vector(s)).hex() for s in slots], coverage=assignment
            )
            output.setdefault(name, {})[label] = result
            print(
                name,
                label,
                len(slots),
                result["incompatible_indices"],
                result["hex"],
                flush=True,
            )
    output["gates"] = {}
    for k, (raw, net, _) in devices.items():
        scenes = {pair: list(by_index.values()) for pair, by_index in tests[k].items()}
        output["gates"][k] = execute(
            k + "-short", raw, net, scenes, records[k]["registers"] == 400, True
        )
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    export("diagnostic.json", formatted(search(a)), a.write)
