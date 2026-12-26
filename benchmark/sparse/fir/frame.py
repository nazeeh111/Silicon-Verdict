"""Fixed four-sample tasks, implementation sources and transition inputs."""

import argparse
from functools import lru_cache
from hashlib import sha256
from itertools import product
from math import gcd
from pathlib import Path

from benchmark.product.truth import columns

from .. import lock, vectors
from ..program import canonical, exact, need, sha
from . import domain

HERE = Path(__file__).resolve().parent
FRAME = HERE / "frame.json"
PLAN = "ac07b9bb33d3db49d4c85cfb0ff77c1be536d51115d696b078496eb2e2232b30"
REG = "bbbb818baad49537671cd54248c75aa40c546c98"
PREDICTION = HERE / "predictions.json"
PAIRS = tuple(
    (k, s - k)
    for s in range(5, 9)
    for k in range(1, (s + 1) // 2)
    if gcd(k, s - k) == 1
)
TASKS = tuple(product(range(8), repeat=2))
BASELINES = ("direct", "balanced", "folded", "digits", "csa", "majority")
SUBSTITUTIONS = ("contract", "sparse", "dense", "shift")
METHODS = (*BASELINES, "coupled", "weave", *SUBSTITUTIONS)
MAPS = tuple("map-" + k for k in "abcd")
ROUTES = tuple("abcdefgh")


def task(i, v):
    need(exact(i, 8) and exact(v, 8), "task")
    return f"f{i}v{v}"


def coefficients(i, v):
    task(i, v)
    a, b = PAIRS[i][:: (-1 if v & 1 else 1)]
    if v & 2:
        b = -b
    s = -1 if v & 4 else 1
    return (a, b, s * b, s * a)


def substitute(method):
    """Use the exact retained five-input 3:2 graph, bus-expanded to ten bits."""
    original = lock.sources()[2, 0, method]
    need(method in SUBSTITUTIONS and original, "missing solution")
    block = original.splitlines()[1:-2]
    # 2*(p0 & p3), 2*(p1 & p2), p0 XOR p3.
    ports = ("(p0 << 1)", "(p3 << 1)", "(p1 << 1)", "(p2 << 1)", "(p0 ^ p3)")
    body = []
    for line in block:
        need(line.startswith("wire [7:0] "), "cell format")
        text = "wire [9:0] " + line[len("wire [7:0] ") :]
        for j, var in enumerate(ports):
            text = text.replace(f"x[{j * 8 + 7}:{j * 8}]", var)
        need("x[" not in text and "8'" not in text, "incomplete substitution")
        body.append(text)
    return body


def source(i, v, method):
    c = coefficients(i, v)
    a, b = map(abs, c[:2])
    need(method in METHODS, "method")
    lines = ["module dut(input [23:0] x, output [9:0] y);"]

    def wire(name, expr, n=10):
        lines.append(f"wire [{n - 1}:0] {name} = {expr};")
        return name

    for j, w in enumerate(c):
        wire(f"u{j}", ("~" if w < 0 else "") + f"x[{6 * j + 5}:{6 * j}]", 6)

    def extend(j):
        return "{4'b0,u" + str(j) + "}"

    def shift(j, k):
        return f"({extend(j)} << {k})"

    def reduce3(tag, j, k, l):
        s = wire("s" + tag, f"{j} ^ {k} ^ {l}")
        h = wire("h" + tag, f"(({j} & {k}) | (({j} ^ {k}) & {l})) << 1")
        return [s, h]

    factors = [f"(10'd{abs(w)} * {extend(j)})" for j, w in enumerate(c)]
    if method == "direct":
        result = " + ".join(factors)
    elif method in ("folded", "coupled"):
        outer = wire("outer", "{1'b0,u0} + {1'b0,u3}", 7)
        inner = wire("inner", "{1'b0,u1} + {1'b0,u2}", 7)
        if method == "folded":
            result = f"(10'd{a} * outer) + (10'd{b} * inner)"
        else:
            wire("both", "{1'b0,outer} + {1'b0,inner}", 8)
            larger = outer if a > b else inner
            result = f"(10'd{min(a, b)} * both) + (10'd{abs(a - b)} * {larger})"
    elif method == "digits":
        parts = []
        for j, w in enumerate(c):
            if abs(w) == 7:
                parts.append(f"({shift(j, 3)} - {extend(j)})")
            else:
                parts.extend(shift(j, k) for k in range(3) if abs(w) & (1 << k))
        result = " + ".join(parts)
    elif method == "weave":
        # Interleave partial rows by shift before performing carry-save layers.
        rows = [
            wire(f"r{k}{j}", shift(j, k))
            for k in range(3)
            for j, w in enumerate(c)
            if (abs(w) >> k) & 1
        ]
        level = 0
        while len(rows) > 2:
            next_rows = []
            for k in range(0, len(rows), 3):
                group = rows[k : k + 3]
                next_rows.extend(
                    reduce3(f"{level}_{k}", *group) if len(group) == 3 else group
                )
            rows = next_rows
            level += 1
        result = " + ".join(rows)
    else:
        products = [wire(f"p{j}", term) for j, term in enumerate(factors)]
        if method == "balanced":
            result = "(p0 + p3) + (p1 + p2)"
        elif method == "csa":
            u, w = reduce3("0", *products[:3])
            result = " + ".join(reduce3("1", u, w, "p3"))
        else:
            if method == "majority":
                wire("a", "(p0 & p3) << 1")
                wire("b", "(p1 & p2) << 1")
                wire("c", "p0 ^ p3")
                wire("lo", "a ^ b ^ c")
                wire("hi", "(a & b) | (b & c) | (a & c)")
            else:
                lines.extend(substitute(method))
            result = "lo + (hi << 1) + (p1 ^ p2)"
    return "\n".join([*lines, "assign y = " + result + ";", "endmodule", ""])


@lru_cache(64)
def mixed(i, v):
    c = coefficients(i, v)
    return "".join(
        f"{domain.scalar(c, int.from_bytes(word, 'little')):03x}{word[::-1].hex()}\n"
        for word in vectors.rows(0)[:4096]
    )


@lru_cache(4)
def golden(width, key, initial):
    need(width == 0, "physical three-byte port")
    coeff = coefficients(*key)
    invert = 0xFFFFFF if initial else 0
    return columns(
        (
            domain.scalar(coeff, int.from_bytes(w, "little") ^ invert)
            for w in vectors.rows(0)
        ),
        10,
    )


@lru_cache(None)
def propose():
    need(
        sha(HERE / "plan.md") == PLAN
        and sha(lock.FRAME)
        == "a7ccd5c98dbf8ec92d0a21bf9a016f2017cc8b575c1b2411da806b6f2e46f92c",
        "changed registration",
    )
    prior = lock.check()
    inputs = vectors.rows(0)
    labels = {}
    filters = {}
    distinct = {}
    jobs = {}
    tests = {}
    for i, v in TASKS:
        name = task(i, v)
        filters[name] = list(coefficients(i, v))
        tests[name] = lock.digest(mixed(i, v))
        group = labels[name] = {}
        for method in METHODS:
            code = source(i, v, method)
            label = distinct.setdefault(code, name + "-" + method)
            need(
                jobs.setdefault(label, (i, v, code)) == (i, v, code),
                "alias crosses tasks",
            )
            group[method] = label
    hashes = {k: lock.digest(item[-1]) for k, item in jobs.items()}
    need(
        len(inputs) == 65536
        and len(set(hashes.values())) == len(jobs)
        and not set(hashes.values())
        & {r["source"] for r in prior["candidates"].values() if r},
        "domain or identity",
    )
    return {
        "schema": "sv-four-tap-input-v1",
        "physical": False,
        "approved": False,
        "plan": PLAN,
        "registration": REG,
        "parent": sha(lock.FRAME),
        "transition_sha256": sha256(b"".join(inputs)).hexdigest(),
        "mixed": tests,
        "labels": labels,
        "coefficients": filters,
        "sources": hashes,
    }, jobs


@lru_cache(None)
def inputs():
    data = propose()
    need(canonical(data[0]) == FRAME.read_bytes(), "different population")
    return data


def jobs(phase):
    all_jobs = inputs()[1]
    if phase == "all":
        return all_jobs
    need(phase in (*MAPS, *ROUTES), "unknown partition")
    selected = (
        (lambda i: i // 2 == MAPS.index(phase))
        if phase in MAPS
        else (lambda i: i == ROUTES.index(phase))
    )
    return {k: v for k, v in all_jobs.items() if selected(v[0])}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--show", help="print one registered label")
    a = cli.parse_args()
    if a.record:
        data = canonical(propose()[0])
        with FRAME.open("xb") as stream:
            stream.write(data)
    doc, unique = inputs()
    if a.show:
        name, label = a.show.split("-")
        print(unique[doc["labels"][name][label]][2], end="")
    else:
        print(
            len(TASKS),
            "tasks",
            len(METHODS) * len(TASKS),
            "labels",
            len(unique),
            "sources",
        )
        print("Partitions", {k: len(jobs(k)) for k in (*MAPS, *ROUTES)})
        print("Frame", sha(FRAME))
