"""Supplement the immutable primary census with the complete second-run frame."""

import json
from functools import lru_cache

from . import identity, issue, lock, rtl
from .program import HERE, MODES, canonical, need, sha

REPLAY = HERE / "repeat.json"


@lru_cache(None)
def population():
    """A job identifies exact source bytes, the task and its immutable test inputs."""
    original = lock.check()
    baseline = issue.read("first")[1]
    again = issue.read("replay")[1]
    sources = lock.sources()
    jobs = {lock.label(*task): (*task[:2], sources[task]) for task in lock.unique()}
    by_source = {rec[2]: name for name, rec in jobs.items()}
    need(len(by_source) == len(jobs) == original["jobs"], "duplicate primary job")
    repeat = {}
    changes = {}
    for task, text in sources.items():
        p, m, k = task
        key = lock.label(*task)
        if k in MODES:
            x, y = baseline[task], again[task]
            changes[key] = identity.relation(p, m, x, y)
            text = rtl.source(p, m, k, y) if y else None
        if text is None:
            repeat[key] = None
            continue
        if text not in by_source:
            label = key + "-repeat"
            jobs[label] = (p, m, text)
            by_source[text] = label
        name = by_source[text]
        need(jobs[name] == (p, m, text), "source reused in different task")
        repeat[key] = {"job": name, "source": lock.digest(text)}
    receipt = {
        "primary": sha(lock.FRAME),
        "repeat": sha(issue.ROOT / "replay" / "programs.json"),
        "jobs": len(jobs),
        "comparison": changes,
        "candidates": repeat,
    }
    return receipt, jobs


@lru_cache(None)
def jobs():
    registered, items = population()
    need(
        canonical(json.loads(REPLAY.read_bytes())) == canonical(registered),
        "second run drift",
    )
    return items


def candidates(run):
    need(run in ("first", "replay"), "inference role")
    jobs()
    return (lock.check() if run == "first" else population()[0])["candidates"]


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--lock"]:
        with REPLAY.open("x") as f:
            f.write(json.dumps(population()[0], indent=2, sort_keys=True) + "\n")
    print(
        "all jobs",
        len(jobs()),
        [sum(a == p for a, _, _ in jobs().values()) for p in range(4)],
        sha(REPLAY),
    )
