"""Construct and replay signed pair bounds, comparing to published truth only at audit."""

import argparse
import gzip
import itertools
import json
import math
import struct
import subprocess
from collections import Counter
from pathlib import Path

from .. import audit, workload
from ..audit import ensure, hashbytes
from . import bounds as b
from . import limits

STORE = limits.HERE
SCORES = (*b.METHODS, "exact")
ROW = struct.Struct("<" + "qq" * len(SCORES))
STAGES = ("original", "cancel", *b.METHODS[2:], "exact")
SCALE = 500000


def pack(maps, stimulus):
    ensure(tuple(maps) == SCORES and 1 <= len(stimulus) <= 8192, "format")
    ij = sorted(set().union(*maps.values()))
    blob = bytearray(struct.pack("<II", len(stimulus), len(ij)))
    blob.extend(workload.stimulus(stimulus))
    norms = [0] * len(maps)
    for i, j in ij:
        ensure(0 <= i <= j < len(stimulus), "invalid index")
        blob.extend(struct.pack("<HH", i, j))
        endpoints = []
        for m, form in enumerate(maps.values()):
            p, q = form.get((i, j), (0, 0))
            ensure(p <= q, "inverted term")
            x, y = math.floor(p * SCALE), math.ceil(q * SCALE)
            norms[m] += max(y, -x)
            ensure(norms[m] < 2**63, "integer overflow")
            endpoints.extend((x, y))
        blob.extend(ROW.pack(*endpoints))
    return bytes(blob), norms


def executable(folder):
    folder.mkdir(exist_ok=True, parents=True)
    app = folder / "products"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O3",
            STORE / "products.cpp",
            "-o",
            app,
        ],
        check=True,
    )
    return app


def protect(path, data):
    if not path.exists():
        with path.open("xb") as fp:
            fp.write(data)
    ensure(path.read_bytes() == data, "different stored product " + path.name)


def build(mode, folder):
    ensure(hashbytes((STORE / "plan.md").read_bytes()) == limits.PLAN, "wrong plan")
    data = workload.info(mode)
    stimuli = workload.planes_for(mode, data)
    cases = data["cases"]
    graphs = {k: b.Network(v["projection"]) for k, v in cases.items()}
    ensure(
        all(g.names == sorted(stimuli) for g in graphs.values()),
        "unmatched boundary order",
    )
    # Produce every cheap polynomial without any exact coupled-solve inputs.
    screens = {
        (i, j): b.screen(graphs[i], graphs[j])
        for i, j in itertools.combinations(audit.CANDIDATES[mode], 2)
    }
    # Only now solve for comparison and check coefficient membership.
    oracle = workload.matrices(data)
    app = executable(folder)
    for (i, j), (estimates, stats) in screens.items():
        exact = b.exact_delta(graphs[i], graphs[j])
        b.check_forms(oracle[i], oracle[j], estimates, exact)
        maps = {**estimates, "exact": exact}
        raw, norms = pack(maps, stimuli)
        answer = subprocess.run(
            [app], input=raw, stdout=subprocess.PIPE, check=True, timeout=3600
        ).stdout
        ensure(len(answer) == ROW.size * 65536, "missing product")
        report = {
            "groups": stats,
            "term_counts": {name: len(m) for name, m in maps.items()},
            "complete_terms": [len(oracle[key]["full"]) for key in (i, j)],
            "full_reductions_matched": True,
            "absolute_limits": norms,
            "function": data["gate_response"],
            "model": workload.PINS[mode],
            "assignment": mode,
            "keys": [i, j],
            "raw": hashbytes(raw),
            "product": hashbytes(answer),
            "source": hashbytes((STORE / "products.cpp").read_bytes()),
            "scale": SCALE,
            "order": SCORES,
        }
        name = i + "-" + j
        protect(folder / (name + ".bin"), answer)
        protect(
            folder / (name + ".json"),
            json.dumps(report, sort_keys=True, indent=2).encode(),
        )
        print(name, len(exact), "terms", hashbytes(answer), flush=True)


def unpack(v):
    return dict(zip(SCORES, zip(v[::2], v[1::2], strict=True), strict=True))


def bounds(r, first, second, result):
    x, y = 18 + 12 * first, 18 + 12 * second
    # Each screen sees only L and U in the two original records.
    lo = int(r[x + 3]) - int(r[y + 10])
    hi = int(r[x + 10]) - int(r[y + 3])
    ensure(lo <= hi and all(a <= z for a, z in result.values()), "inverted interval")
    original = lo, hi
    cancelled = b.refine(original, (result["floor"][0], result["ceiling"][1]))
    stages = {"original": original, "cancel": cancelled}
    one = two = cancelled
    for t in b.STEPS:
        alone = f"single-{t}"
        joint = f"paired-{t}"
        one = b.refine(one, result[alone])
        two = b.refine(two, b.refine(one, result[joint]))
        stages[alone] = one
        stages[joint] = two
    stages["exact"] = result["exact"]
    return [stages[m] for m in STAGES]


def counts(v):
    return {m: dict(sorted(c.items())) for m, c in v.items()}


def classify(pairs, masks, nlabels):
    """A wins only if every A versus B comparison proves it wins."""
    tally = [0] * nlabels
    for (i, j), s in zip(pairs, masks, strict=True):
        if s:
            tally[i if s == -1 else j] += 1
    ensure(tally.count(nlabels - 1) <= 1, "contradictory winners")
    return tally.index(nlabels - 1) if nlabels - 1 in tally else None


def get_sign(box):
    a, z = box
    ensure(a <= z, "inverted")
    return int(a > 0) - int(z < 0)


def read_product(folder, data, i, j):
    tag = i + "-" + j
    tab = json.loads((folder / (tag + ".json")).read_bytes())
    raw = (folder / (tag + ".bin")).read_bytes()
    ensure(
        len(raw) == 65536 * ROW.size
        and tab["product"] == hashbytes(raw)
        and tab["keys"] == [i, j]
        and tab["function"] == data["gate_response"]
        and tab["model"] == workload.PINS[data["assignment"]]
        and tab["source"] == hashbytes((STORE / "products.cpp").read_bytes())
        and tab["scale"] == SCALE
        and tab["order"] == list(SCORES)
        and tab["full_reductions_matched"],
        "paired inputs",
    )
    return tab, raw


def score(mode, folder, record):
    data, _, doc, rows = audit.records(mode)
    names = audit.CANDIDATES[mode]
    pairs = list(itertools.combinations(range(len(names)), 2))
    stats = {}
    products = []
    pair_counts = {}
    for i, j in pairs:
        a, z = names[i], names[j]
        info, out = read_product(folder, data, a, z)
        stats[a + "-" + z] = info
        products.append(out)
        pair_counts[i, j] = {m: Counter() for m in STAGES}
    answers = {m: Counter() for m in STAGES}
    details = {}
    stream = bytearray(65536 * len(pairs) * len(STAGES))
    seen = bytearray(65536)
    for r in rows:
        word = int(r[0])
        ensure(not seen[word], "duplicate input")
        seen[word] = 1
        changing = int(r[3]) != 0
        capture = word in doc["examples"].values()
        all_orders = []
        for index, (i, j) in enumerate(pairs):
            pf = unpack(ROW.unpack_from(products[index], word * ROW.size))
            chain = bounds(r, i, j, pf)
            if capture:
                details.setdefault(str(word), {})[names[i] + "-" + names[j]] = dict(
                    zip(STAGES, chain, strict=True)
                )
            # Audit against both the changed-block and original separate scores.
            full_low = int(r[23 + i * 12]) - int(r[29 + j * 12])
            full_high = int(r[29 + i * 12]) - int(r[23 + j * 12])
            q = full_low, full_high
            sign = get_sign(q)
            exact = chain[-1]
            b.refine(q, exact)
            ensure(
                bool(sign) == changing and get_sign(exact) == sign,
                "missed exact decision",
            )
            mask = []
            for m, result in zip(STAGES, chain, strict=True):
                b.refine(result, exact)
                b.refine(result, q)
                order = get_sign(result)
                ensure(order in (0, sign), "false certificate")
                if not changing:
                    ensure(result == (0, 0), "failed zero-change control")
                else:
                    pair_counts[i, j][m][
                        {-1: "first", 0: "unresolved", 1: "second"}[order]
                    ] += 1
                mask.append(order)
            start = (word * len(pairs) + index) * len(STAGES)
            stream[start : start + len(mask)] = bytes(v + 1 for v in mask)
            all_orders.append(mask)
        for m, signs in zip(STAGES, zip(*all_orders, strict=True), strict=True):
            pick = classify(pairs, signs, len(names))
            chosen = None if pick is None else names[pick]
            ensure(chosen is None or changing and chosen == r[14], "wrong optimum")
            if m == "original":
                ensure((chosen or "") == r[16], "different original certificate")
            if changing:
                answers[m][chosen or "unresolved"] += 1
    ensure(
        all(seen) and all(sum(c.values()) == 65280 for c in answers.values()),
        "missing words",
    )
    proven = {m: 65280 - c.get("unresolved", 0) for m, c in answers.items()}
    ensure(
        proven["original"] == doc["slices"]["all"]["certified"]
        and proven["exact"] == 65280,
        "wrong baseline",
    )
    body = {
        "protocol": "paired signed screening after known outcomes",
        "plan": limits.PLAN,
        "revision": limits.REV,
        "sealed_outcomes": audit.PINS[mode],
        "physical": False,
        "approved": False,
        "n": 65536,
        "controls": 256,
        "changing": 65280,
        "false_signs": 0,
        "false_winners": 0,
        "metadata": stats,
        "stages": STAGES,
        "signs_sha256": hashbytes(stream),
        "decision": counts(answers),
        "certified": proven,
        "signs": {
            names[i] + "-" + names[j]: counts(pair_counts[i, j]) for i, j in pairs
        },
        "examples": details,
    }
    dest = STORE / (mode + "-signs.bin.gz")
    if record:
        with dest.open("xb") as f:
            f.write(gzip.compress(bytes(stream), mtime=0))
    ensure(gzip.decompress(dest.read_bytes()) == stream, "changed masks")
    print(mode, "unique certificates", proven, flush=True)
    limits.output(body, STORE / (mode + "-result.json"), record)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=audit.CANDIDATES)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--record", action="store_true")
    opt = p.parse_args()
    build(opt.mode, opt.out)
    score(opt.mode, opt.out, opt.record)
