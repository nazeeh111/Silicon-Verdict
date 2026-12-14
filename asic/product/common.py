"""Count shared signed witnesses. Explore a separate, relaxed internal polarity condition."""

import gzip
import json
from collections import defaultdict
from itertools import combinations, product

from benchmark.product import evidence, issue
from benchmark.product.sources import dump, need, sha
from benchmark.product.truth import MASK

from . import coverage, net, pairs

SPEC = "5d6c2edcc4c237e13ce9b42c9d8759f439216639338b3f59b4984b53a7749c09"


def projections(core, path):
    a = b = MASK
    for k, pol in path["pins"]:
        a &= pairs.match(core.values[k], pol)
        b &= pairs.match(core.values[k], 1 - pol)
    return a, b


def joint(items):
    left = right = MASK
    sides = []
    common = set()
    stable = MASK
    for _, core, path in items:
        a, b = projections(core, path)
        left &= a
        right &= b
        sides.extend(core.values[k] for k in path["sides"])
        src = path["launch"]
        common.add(src)
        settled = core.stability(src)
        for k in path["sides"]:
            stable &= settled[k]
    n, w = pairs.common(left, right, sides)
    equal = pairs.answer(*w) if n else None
    singles = 0
    example = None
    if len(common) == 1:
        (source,) = common
        valid = left & pairs.flip(right, source) & stable
        for word in sides:
            valid &= MASK ^ (word ^ pairs.flip(word, source))
        singles = valid.bit_count()
        if singles:
            u = pairs.first(valid)
            example = pairs.answer(u, u ^ (1 << source))
    need(singles <= n <= left.bit_count() * right.bit_count(), "intersection")
    return {
        "labels": [k for k, _, _ in items],
        "bits": [p["bit"] for _, _, p in items],
        "initial": left.bit_count(),
        "final": right.bit_count(),
        "equal": n,
        "witness": equal,
        "stable_single": singles,
        "stable_witness": example,
    }


def relaxed(core, path):
    # For each orientation, group internal-bit signatures on the two projections.
    # Complementing the final signature reduces the join to exact equality.
    start, *inside, end = path["pins"]
    a, b = projections(core, {"pins": [start, end]})

    def signatures(words, flip):
        buckets = defaultdict(lambda: [0, None])
        table = [core.values[w].to_bytes(8192, "little") for w, _ in inside]
        packed = words.to_bytes(8192, "little")
        for n, byte in enumerate(packed):
            if not byte:
                continue
            for j in range(8):
                if byte & (1 << j):
                    sig = 0
                    for col in table:
                        sig = (sig << 1) | (((col[n] >> j) & 1) ^ flip)
                    row = buckets[sig]
                    if not row[0]:
                        row[1] = n * 8 + j
                    row[0] += 1
        return buckets

    l = signatures(a, 0)
    r = signatures(b, 1)
    keep = l.keys() & r.keys()
    count = sum(l[k][0] * r[k][0] for k in keep)
    if not count:
        return {"count": 0, "example": None}
    u, v = min((l[k][1], r[k][1]) for k in keep)
    need(
        all(
            pairs.level(core.values[w], u) != pairs.level(core.values[w], v)
            for w, _ in path["pins"]
        ),
        "non-transition",
    )
    other = [w for w, d in inside if pairs.level(core.values[w], u) != d]
    changes = [
        w
        for w in path["sides"]
        if pairs.level(core.values[w], u) != pairs.level(core.values[w], v)
    ]
    return {
        "count": count,
        "example": pairs.answer(u, v),
        "opposite": other,
        "changing_sides": changes,
    }


def selected():
    lock = evidence.load(issue.BEFORE)
    return [lock["choices"][k] for k in ("operator", "published", "proposed")]


def bank(stage, side, files):
    result = {}
    summary = evidence.read(stage)
    for label in summary:
        blob = coverage.recover(stage, files, label)
        identity = summary[label]
        text = blob["net.v" if stage == "mapped" else side + "/routed.v"]
        h = (
            identity["map"]
            if stage == "mapped"
            else identity["sides"][side]["net_sha256"]
        )
        need(sha(text.encode()) == h, "cell graph")
        result[label] = net.Isolated(text)
    return result


def group(stage, cores, proofs, rows):
    choices = selected()
    tests = {}
    restricted = defaultdict(list)
    alternatives = {}
    included = {}
    for row in rows:
        name, bit = row["method"], row["bit"]
        saved = proofs[name]["tests"][row["test"]]
        spec = saved["spec"]
        need(sha(dump(spec)) == row["path"] and bit == spec["bit"], "path digest")
        tests[name, bit] = spec
        included[name] = row["included_in_comparison"]
        n = saved["counts"]["programmable"]["equal"]["count"]
        if n and name in choices:
            restricted[name].append((row["requirement_fs"], bit))
        if row["limiting"]:
            alt = relaxed(cores[name], spec)
            strict = saved["counts"]["programmable"]["direction"]["count"]
            need(strict <= alt["count"], "relaxed ordering count")
            alternatives[name + "/" + str(bit)] = {
                **alt,
                "strict": strict,
                "included": included[name],
            }
    pool = {}
    jobs = []

    def check(names, bits):
        case = [(k, cores[k], tests[k, b]) for k, b in zip(names, bits, strict=True)]
        item = joint(case)
        item["included"] = all(included[k] for k in names)
        for flag in ("witness", "stable_witness"):
            if item[flag]:
                jobs.append((case, item[flag]))
        return item

    for names in (*combinations(choices, 2), tuple(choices)):
        rows = [check(names, [b] * len(names)) for b in range(16)]
        individual = []
        for k in names:
            q = restricted[k]
            individual.append([b for value, b in q if value == max(q)[0]])
        pool["/".join(names)] = {
            "rows": rows,
            "individual_maxima": [check(names, seq) for seq in product(*individual)],
        }
    return {"stage": stage, "groups": pool, "relaxed": alternatives}, jobs


def inputs(stage):
    need(sha((coverage.HERE / "common.md").read_bytes()) == SPEC, "diagnostic")
    data = gzip.decompress((coverage.OUTPUT / (stage + "-paths.json.gz")).read_bytes())
    need(sha(data) == coverage.PINS[stage], "coverage source")
    doc = json.loads(data)
    return coverage.decode(doc), doc["proofs"]
