"""Cross-check the stable-pin census and count independent Boolean cofactors."""

import argparse
import gzip
import json
from functools import lru_cache
from itertools import product

from benchmark.product.sources import dump, need, sha
from benchmark.product.truth import MASK
from characterization.exercise.model import Signal, logic

from . import chains, coverage, device, integrated, net, preflight

PLAN = "63e81bb4b5185428349d6d8de604205dee864c4a8a0fb95b41ea64036cbb8d4b"
PINS = {
    "mask": "05a95996ae56311b1838ac374f7f54dd5ecf4d878779a3b1e706cec8d3a320ae",
    "mapped": "8b0f87345b5d771703cfa4edabbee7b9f828f2ff8e636e349ef90976143923cf",
}


@lru_cache(None)
def table(kind, out, pin):
    """Exact Boolean cofactor pair on every possible combination of side inputs."""
    expr, keys, _ = net.cell(kind, out)
    need(pin in keys and 1 <= len(keys) <= 6, "gate shape")
    other = sorted(keys - {pin})
    result = []
    for levels in product((0, 1), repeat=len(other)):
        sides = list(zip(other, levels, strict=True))
        assignment = {p: Signal(MASK * x, MASK) for p, x in sides}
        y = [
            logic(expr, {**assignment, pin: Signal(x * MASK, MASK)}).value
            for x in (0, 1)
        ]
        need(set(y) <= {0, MASK}, "gate response")
        result.append((tuple(sides), (int(bool(y[0])), int(bool(y[1])))))
    return tuple(result)


def influence(rows, values, active):
    """Intersect constraints for every input level consistent with the stable pins."""
    positive = negative = active
    covered = 0
    for levels, response in rows:
        possible = active
        for name, level in levels:
            old, _, stable = values[name]
            possible &= ~(stable & (old ^ (level * MASK)))
        covered |= possible
        if response != (0, 1):
            positive &= ~possible
        if response != (1, 0):
            negative &= ~possible
    need(
        covered == active and not positive & negative,
        "truth table does not partition assignments",
    )
    return positive | negative


def forward(word, launch, values):
    c = word.c
    strict = {k: (MASK if k == word.current[launch] else 0) for k in word.roots}
    relaxed = dict(strict)
    for k in word.order:
        out = c.outputs[k]
        before, after, _ = values[out]
        strict[out] = relaxed[out] = 0
        change = before ^ after
        if not change:
            continue
        ports = c.ins[k]
        row = {pin: values[wire] for pin, wire in ports.items()}
        for p, w in ports.items():
            active = relaxed[w] & change
            if not active:
                continue
            certain = strict[w] & change
            for pin, v in row.items():
                if p != pin:
                    certain &= v[2]
            permissive = influence(table(c.pins[k][0], c.output(k), p), row, active)
            need(
                not strict[out] & certain
                and not relaxed[out] & permissive
                and certain & permissive == certain,
                "ambiguous transfer",
            )
            strict[out] |= certain
            relaxed[out] |= permissive
    return [(strict[w], relaxed[w]) for w in word.ends]


def support(mask):
    pairs = {i: mask[i] & mask[5 - i] for i in range(3)}
    return {
        **{f"word{i}": v for i, v in enumerate(mask)},
        **{f"copies{i}": v for i, v in pairs.items()},
        **{f"pair{i}{j}": pairs[i] & pairs[j] for i, j in chains.COMPARISONS},
        "all": pairs[0] & pairs[1] & pairs[2],
    }


def measure(text):
    need(sha((device.BASE / "projection.md").read_bytes()) == PLAN, "protocol change")
    c = integrated.Circuit(text)
    results = []
    totals = {}
    for launch, bit, data, changes, paths, masks, both, six in chains.windows(c):
        if bit == 0:
            flags = [forward(w, launch, v) for w, v in zip(c.words, data, strict=True)]
            print("Checked launch", launch, flush=True)
        strict = [x[bit][0] for x in flags]
        extra = [x[bit][1] for x in flags]
        need(strict == masks, "independent coverage traversal differed")
        a, b = support(strict), support(extra)
        need(
            a["all"] == six
            and all(a[f"pair{i}{j}"] == n for (i, j), n in both.items()),
            "intersections",
        )
        row = {
            "launch": launch,
            "bit": bit,
            "changes": changes.bit_count(),
            "classes": [len(r) for r in paths],
            "masks": sha(
                b"".join(z.to_bytes(8192, "little") for z in [changes, *strict, *extra])
            ),
        }
        for tag, group in (("strict", a), ("cofactor", b)):
            row[tag] = {k: v.bit_count() for k, v in group.items()}
        for k in a:
            need(
                changes & b[k] == b[k] and b[k] & a[k] == a[k],
                "flags outside denominator",
            )
            t = totals.setdefault(
                k,
                {
                    "strict": 0,
                    "cofactor": 0,
                    "strict_positions": 0,
                    "cofactor_positions": 0,
                },
            )
            for label in ("strict", "cofactor"):
                v = row[label][k]
                t[label] += v
                t[label + "_positions"] += int(v > 0)
        results.append(row)
    variation = {}
    for k in range(3):
        names = [f"word{i}" for i in chains.banks(k)]
        variation[str(k)] = {}
        for condition in ("strict", "cofactor"):
            variation[str(k)][condition] = [
                [r["launch"], r["bit"], *(r[condition][n] for n in names)]
                for r in results
                if r[condition][names[0]] != r[condition][names[1]]
            ]
    return {
        "plan": PLAN,
        "net": sha(text.encode()),
        "physical": False,
        "approved": False,
        "labels": chains.labels(),
        "layout": c.inventory(),
        "grid": results,
        "totals": totals,
        "replicas": variation,
        "population": 16 * 16 * 65536,
        "changes": sum(v["changes"] for v in results),
        "positions": sum(v["changes"] > 0 for v in results),
    }


def replay(key="mapped", live=False, record=False):
    path = coverage.OUTPUT / (key + "-projection.json")
    if key == "mapped":
        body = gzip.decompress(preflight.BUNDLE.read_bytes())
        need(sha(body) == preflight.PIN, "mapping")
        text = json.loads(body)["mapped.v"]
    elif key == "mask":
        from . import routed

        text = routed.read()["net"]
    else:
        from . import delivery

        text = delivery.record(key)[1].decode()
    if live or record:
        coverage.save(path, dump(measure(text)), record)
    doc = path.read_bytes()
    need((record and key not in PINS) or sha(doc) == PINS[key], "unbound projection")
    data = json.loads(doc)
    rows = data["grid"]
    need(
        data["plan"] == PLAN == sha((device.BASE / "projection.md").read_bytes())
        and data["physical"] is data["approved"] is False
        and data["net"] == sha(text.encode())
        and [(r["launch"], r["bit"]) for r in rows]
        == list(product(range(16), repeat=2))
        and data["changes"] == sum(v["changes"] for v in rows) == 4848672
        and data["positions"] == 200
        and data["labels"] == chains.labels(),
        "coverage or source changed",
    )
    for name, t in data["totals"].items():
        for k in ("strict", "cofactor"):
            need(
                t[k] == sum(r[k][name] for r in rows)
                and t[k + "_positions"] == sum(r[k][name] > 0 for r in rows),
                "wrong count",
            )
    print("PROJECTION", key, sha(doc), data["totals"]["all"])
    print("Differences", data["replicas"])
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("key", choices=("mapped", "mask", "maskwide"))
    p.add_argument("--live", action="store_true")
    p.add_argument("--record", action="store_true")
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    if a.fetch:
        from benchmark.product import asic

        asic.flow.pdk(True)
    replay(a.key, a.live or a.fetch, a.record)
