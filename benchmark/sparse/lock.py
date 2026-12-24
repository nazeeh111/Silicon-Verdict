"""Fix all word-level sources and input transitions before the first synthesis."""

import json
from functools import lru_cache
from hashlib import sha256

from . import issue, rtl, vectors
from .program import CONTROLS, HERE, MODES, canonical, need, sha

FRAME = HERE / "frame.json"
METHODS = (*CONTROLS, *MODES)


def label(p, m, k):
    return f"p{p}m{m}-{k}"


@lru_cache(None)
def sources():
    _, proposals = issue.read("first")
    # Preserve unsuccessful labels explicitly. A duplicate source uses exactly one job.
    return {
        (p, m, k): (
            None
            if k in MODES and proposals[p, m, k] is None
            else rtl.source(p, m, k, proposals.get((p, m, k)))
        )
        for p in range(4)
        for m in range(8)
        for k in METHODS
    }


def digest(raw):
    return sha256(raw.encode()).hexdigest()


def unique(p=None):
    result = {}
    for task, program in sources().items():
        if program and (p is None or task[0] == p):
            result.setdefault(program, task)
    return list(result.values())


def frame():
    entries = {}
    first = {}
    for task, program in sources().items():
        key = label(*task)
        entries[key] = (
            None
            if not program
            else {"job": first.setdefault(program, key), "source": digest(program)}
        )
    inputs = {}
    for p in range(4):
        rows = vectors.rows(p)
        inputs[str(p)] = {
            "count": len(rows),
            "distinct": len(set(rows)),
            "frame": sha256(b"".join(rows)).hexdigest(),
            "mixed": [digest(vectors.hex_file(p, m)) for m in range(8)],
        }
    return {
        "version": 1,
        "programs": sha(issue.ROOT / "first" / "programs.json"),
        "candidates": entries,
        "inputs": inputs,
        "jobs": len(first),
    }


@lru_cache(None)
def check():
    data = frame()
    need(
        canonical(json.loads(FRAME.read_bytes())) == canonical(data),
        "source population or stimulus changed",
    )
    return data


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--lock"]:
        with FRAME.open("x") as f:
            f.write(json.dumps(frame(), indent=2, sort_keys=True) + "\n")
    data = check()
    print(
        "proposed labels",
        len(data["candidates"]),
        "jobs",
        data["jobs"],
        "unavailable",
        sum(x is None for x in data["candidates"].values()),
        "frame",
        sha(FRAME),
    )
