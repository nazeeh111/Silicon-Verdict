"""A matched complement of the fourth input, sampled before any new mappings."""

import argparse
import json
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from benchmark.product.truth import columns

from .. import lock, vectors
from ..fir import domain
from ..fir import frame as parent
from ..program import canonical, need, sha

HOME = Path(__file__).resolve().parent
PLAN = "b3a937dbd5058fa5b898028e6b561eacb9876903596383c626398f81fa601ee9"
REG = "10158221ae0d9c6ff67f6123b8e2ef8dd6830a3a"
ANCESTOR = "894c0574158068073604b5b6f3e8face35f9babc86c92343626a30fd0325b527"
FRAME = HOME / "frame.json"
LABELS = parent.METHODS
MAP = ("map-a", "map-b")
PLACE = ("a", "b", "c", "d")
HIGH = 63 << 18


def lottery(i, v):
    return sha256(f"polarity-v1|f{i}v{v}".encode("ascii")).hexdigest()


TASKS = tuple(
    (i, min(range(j, j + 4), key=lambda v: lottery(i, v)))
    for i in range(8)
    for j in (0, 4)
)


def name(i, v):
    need((i, v) in TASKS, "outside sample")
    return f"p{i}v{v}"


def coefficients(i, v):
    a, b, c, d = parent.coefficients(i, v)
    return (a, b, c, -d)


def source(i, v, method):
    original = parent.source(i, v, method)
    old = "wire [5:0] u3 = " + ("~" if v & 4 else "") + "x[23:18];"
    new = "wire [5:0] u3 = " + ("" if v & 4 else "~") + "x[23:18];"
    need(original.count(old) == 1 and new not in original, "unexpected fourth sample")
    return original.replace(old, new)


def input_word(w):
    return int.from_bytes(w, "little")


@lru_cache(16)
def mixed(i, v):
    old = parent.coefficients(i, v)
    new = coefficients(i, v)
    lines = []
    for b in vectors.rows(0)[:4096]:
        w = input_word(b)
        y = domain.scalar(new, w)
        need(y == domain.scalar(old, w ^ HIGH), "complement mismatch")
        lines.append(f"{y:03x}{w:06x}\n")
    return "".join(lines)


@lru_cache(4)
def golden(width, key, initial):
    need(width == 0, "24-bit pinout")
    c = coefficients(*key)
    reverse = 0xFFFFFF if initial else 0
    return columns(
        (domain.scalar(c, input_word(b) ^ reverse) for b in vectors.rows(0)), 10
    )


def propose():
    need(
        sha(HOME / "plan.md") == PLAN and sha(parent.FRAME) == ANCESTOR,
        "inputs changed",
    )
    old = json.loads(parent.FRAME.read_bytes())
    aliases = {}
    jobs = {}
    funcs = {}
    vectors_sha = {}
    for i, v in TASKS:
        task = name(i, v)
        func = list(coefficients(i, v))
        need(
            func not in old["coefficients"].values() and func not in funcs.values(),
            "prior function",
        )
        funcs[task] = func
        vectors_sha[task] = lock.digest(mixed(i, v))
        distinct = {}
        for tag in LABELS:
            code = source(i, v, tag)
            label = distinct.setdefault(code, task + "-" + tag)
            jobs[label] = (i, v, code)
            aliases.setdefault(task, {})[tag] = label
    sources = {k: lock.digest(text) for k, (_, _, text) in jobs.items()}
    need(
        len(funcs) == 16
        and len(set(sources.values())) == len(jobs)
        and not set(sources.values()).intersection(old["sources"].values()),
        "text reuse",
    )
    trials = {parent.task(i, v): lottery(i, v) for i, v in parent.TASKS}
    return {
        "schema": "sv-polarity-input-1",
        "plan": PLAN,
        "registered": REG,
        "physical": False,
        "approved": False,
        "parent": ANCESTOR,
        "coefficients": funcs,
        "aliases": aliases,
        "transition_sha256": old["transition_sha256"],
        "mixed": vectors_sha,
        "draw": trials,
        "sources": sources,
    }, jobs


@lru_cache(None)
def frozen():
    doc, jobs = propose()
    need(FRAME.read_bytes() == canonical(doc), "changed population")
    return doc, jobs


def group(phase):
    need(phase in MAP + PLACE, "unknown partition")
    slots = MAP if phase in MAP else PLACE
    return {
        job: item
        for job, item in frozen()[1].items()
        if item[0] // (8 // len(slots)) == slots.index(phase)
    }


def stage(phase):
    need(phase in MAP + PLACE, "phase")
    return ("polarity-" if phase in MAP else "process-polarity-") + phase


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--show")
    opt = cli.parse_args()
    if opt.record:
        data, _ = propose()
        with FRAME.open("xb") as dst:
            dst.write(canonical(data))
    doc, unique = frozen()
    if opt.show:
        t, tag = opt.show.split("-")
        print(unique[doc["aliases"][t][tag]][2], end="")
    else:
        print(doc["coefficients"])
        print("Jobs", len(unique), "per phase", {z: len(group(z)) for z in MAP + PLACE})
        print(sha(FRAME))
