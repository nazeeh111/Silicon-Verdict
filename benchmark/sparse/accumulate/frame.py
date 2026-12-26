"""Extend the locked first compressor proposals by one independent summand."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from benchmark.product.truth import columns

from .. import lock, rtl, vectors
from ..program import CONTROLS, MODES, canonical, exact, need, sha

HERE = Path(__file__).resolve().parent
PLAN = "dc6e5c74affd36552394d2cfc01bd836b6ed093335d6dd17540d409905078cba"
REVISION = "616966248061d17c3fbe1a05a6553cb5558f184c"
FRAME = HERE / "frame.json"
PREDICTION = HERE / "predictions.json"
BASELINES = (*CONTROLS, "balanced", "twolevel")
METHODS = (*BASELINES, *MODES)
TASKS = tuple((p, m) for p in range(3) for m in range(8))


def term(p):
    # The new input is the last complete byte, increasing the input width by 8.
    return f"x[{rtl.width(p + 1) - 1}:{rtl.width(p)}]"


def source(p, m, method):
    need(exact(p, 3) and exact(m, 8) and method in METHODS, "task or rule")
    first = lock.sources()
    original = first[p, m, method if method in lock.METHODS else "direct"]
    if original is None:
        return None
    lines = original.splitlines()
    need(
        lines[0].startswith("module dut(")
        and lines[-1] == "endmodule"
        and lines[-2].startswith("assign y = ")
        and lines[-2].endswith(";"),
        "base RTL",
    )
    lines[0] = f"module dut(input [{rtl.width(p + 1) - 1}:0] x, output [9:0] y);"
    last = lines.pop(-2)
    body = [f"wire [7:0] d = {term(p)};"]
    if method == "balanced":
        body.extend(
            [
                "wire [8:0] ab = {1'b0,a} + {1'b0,b};",
                "wire [8:0] cd = {1'b0,c} + {1'b0,d};",
                "assign y = {1'b0,ab} + {1'b0,cd};",
            ]
        )
    elif method == "twolevel":
        body.extend(
            [
                "wire [8:0] u = {1'b0, a ^ b ^ c};",
                "wire [8:0] v = {(a & b) | (b & c) | (a & c), 1'b0};",
                "wire [8:0] w = {1'b0,d};",
                "wire [8:0] s = (u ^ w) ^ v;",
                "wire [8:0] k = (u & w) | ((u ^ w) & v);",
                "assign y = {1'b0,s} + {k,1'b0};",
            ]
        )
    else:
        body.append(last[:-1] + " + {2'b0, d};")
    return "\n".join([*lines[:-1], *body, "endmodule", ""])


# The established test bench uses q = p+1 to represent 3+q physical bytes.
# Convert to the actual number p of AND-products for each new reference.
def oracle(q, m, sequential=False):
    need(type(q) is int and 1 <= q <= 3 and exact(m, 8), "interface")
    prior = rtl.oracle(q, m, sequential)
    target = rtl.reference(q, m)
    need(prior.count(target) == 1, "oracle template")
    # The fourth term is deliberately expressed independently of the HDL splice.
    four = rtl.reference(q - 1, m) + f" + {{2'b0, x[{8 * (q + 2)}+:8]}}"
    return prior.replace(target, four)


def scalar(q, m, word):
    need(1 <= q <= 3 and len(word) == q + 3 and exact(m, 8), "input word")
    return vectors.total(q - 1, m, word[:-1]) + word[-1]


@lru_cache(None)
def mixed(q, m):
    return "".join(
        f"{scalar(q, m, row):03x}{row[::-1].hex()}\n" for row in vectors.rows(q)[:4096]
    )


@lru_cache(None)
def golden(q, m, initial):
    words = vectors.rows(q)
    if initial:
        invert = bytes(range(255, -1, -1))
        words = (w.translate(invert) for w in words)
    return columns((scalar(q, m, w) for w in words), 10)


def task(p, m):
    return f"a{p}m{m}"


def priority(name):
    return name not in BASELINES, name


@lru_cache(None)
def propose():
    need(
        sha(HERE / "plan.md") == PLAN
        and sha(lock.FRAME)
        == "a7ccd5c98dbf8ec92d0a21bf9a016f2017cc8b575c1b2411da806b6f2e46f92c",
        "registration",
    )
    prior = lock.check()
    need(prior["jobs"] == 198, "prior distinct sources")
    unique = {}
    proposals = {}
    labels = {}
    for p, m in TASKS:
        name = task(p, m)
        group = labels[name] = {}
        for method in sorted(METHODS, key=priority):
            text = source(p, m, method)
            if text is None:
                need(method in MODES, "missing baseline")
                group[method] = None
                continue
            label = unique.setdefault(text, name + "-" + method)
            entry = (p, m, text)
            need(proposals.setdefault(label, entry) == entry, "alias drift")
            group[method] = label
    inputs = {
        str(q): {
            "size": len(vectors.rows(q)),
            "frame": hashlib.sha256(b"".join(vectors.rows(q))).hexdigest(),
            "mixed": [lock.digest(mixed(q, m)) for m in range(8)],
        }
        for q in (1, 2, 3)
    }
    book = {
        "schema": "sv-four-term-input-v1",
        "physical": False,
        "approved": False,
        "preregistration": REVISION,
        "plan": PLAN,
        "parent": sha(lock.FRAME),
        "inputs": inputs,
        "labels": labels,
        "sources": {name: lock.digest(row[2]) for name, row in proposals.items()},
    }
    need(
        len(proposals) == len(unique) == len(set(book["sources"].values()))
        and not set(book["sources"].values())
        & {r["source"] for r in prior["candidates"].values() if r},
        "source collision",
    )
    return book, proposals


@lru_cache(None)
def inputs():
    document, entries = propose()
    need(
        json.loads(FRAME.read_bytes()) == document
        and canonical(document) == FRAME.read_bytes(),
        "frame changed",
    )
    return document, entries


def jobs(phase):
    entries = inputs()[1]
    if phase == "map":
        return entries
    need(phase in ("a", "b", "c"), "routing partition")
    return {k: v for k, v in entries.items() if v[0] == "abc".index(phase)}


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--show", help="print one exact Verilog source by job name")
    a = cli.parse_args()
    if a.record:
        with FRAME.open("xb") as f:
            f.write(canonical(propose()[0]))
    doc, examples = inputs()
    if a.show:
        print(examples[a.show][2], end="")
    else:
        print(
            len(TASKS),
            "tasks",
            len(examples),
            "jobs",
            [len(jobs(k)) for k in "abc"],
            "missing labels",
            sum(v is None for g in doc["labels"].values() for v in g.values()),
            sha(FRAME),
        )
