"""Issue source hashes before synthesis. No results from a new tool are consumed."""

import argparse
import itertools
import json
from collections import defaultdict
from contextlib import contextmanager

import digits
import rewrite as r
from rewrite import encoded, hashfile, require

HOUSE = r.HOME.parent
DATA = r.RESULT
LOCK = DATA / "issued.json"
PLANNED = "6eabab5b77adad417d8fb37a91df58eff70c7ee285ce8f2e926980b22488681e"
BUILD = r.ROOT / "build/unmapped"
OUT = BUILD / "records"
FILES = [
    r.HOME / name
    for name in ("plan.md", "rewrite.py", "digits.py", "native.sh", "issue.py")
]
FILES.extend(
    [
        r.HOME / f
        for f in (
            "acquire.py",
            "run.sh",
            "test_rewrite.py",
            "primitives.py",
            "signals.py",
            "test_primitives.py",
            "analysis.md",
            "assess.py",
            "judgment.py",
            "test_join.py",
            "test_judgment.py",
        )
    ]
)
FILES.extend([r.ROOT / "characterization" / f for f in ("cmos5l.json", "library.py")])
FILES.append(r.ROOT / "scripts/transfer.py")
FILES.extend(
    [HOUSE / "recoding" / file for file in ("circuits.py", "score.cpp", "infer.py")]
)
FILES.extend(
    [
        HOUSE / "mirror" / file
        for file in (
            "programs.py",
            "engine.py",
            "interconnect.py",
            "net_check.py",
            "binding.py",
        )
    ]
)
FILES.extend(
    [
        HOUSE / "portability" / file
        for file in (
            "flow.py",
            "reader.py",
            "candidates.py",
            "route.tcl",
            "design.sdc",
            "read.tcl",
        )
    ]
)
FILES.extend(
    [
        r.ROOT / "scripts" / file
        for file in ("screen.py", "designs.py", "ci-toolchain.sh")
    ]
)


def model():
    require(hashfile(digits.SCHEDULE) == PLANNED, "changed frame")
    raw = json.loads(digits.SCHEDULE.read_bytes())
    trace = json.loads(digits.TRACE.read_bytes())
    return raw, digits.verify(raw, trace)


def programs(frame, choices):
    out = {}
    for key, (x, y) in r.tasks(frame).items():
        record = frame["eligibility"][key]["choice"]
        for method in r.METHODS:
            if method == "digits":
                ops = digits.compile_steps(choices[key])
            elif method in record:
                ops = r.source(x, y, record[method]["parameter"])
            else:
                ops = r.code(x, y, method)
            out[key, method] = r.Program(x, y, ops)
    return out


def freeze(frame, choices, exhaustive=False):
    pool = programs(frame, choices)
    digests = defaultdict(list)
    tasks = {}
    for (key, m), g in pool.items():
        if exhaustive:
            g.exhaustive()
        body = g.render()
        src = r.sha(body.encode())
        digests[src].append(key + "/" + m)
        tasks.setdefault(key, {})[m] = {
            "source": src,
            "ops": [list(o) for o in g.ops],
            "adders": g.adders,
        }
    require(
        len(pool) == 288
        and len(tasks) == 32
        and all(
            len({label.split("/")[0] for label in labels}) == 1
            for labels in digests.values()
        ),
        "incomplete issue or alias between tasks",
    )
    return {
        "schema": "sv-before-source-1",
        "frame": PLANNED,
        "creation": r.PRIOR,
        "tool_inputs": {str(f.relative_to(r.ROOT)): hashfile(f) for f in FILES},
        "inference": hashfile(digits.TRACE),
        "methods": list(r.METHODS),
        "programs": tasks,
        "duplicates": [names for names in digests.values() if len(names) > 1],
        "physical": False,
        "approved": False,
        "evidence": "before_mapping",
    }


def verify(exhaustive=False):
    frame, choices = model()
    actual = freeze(frame, choices, exhaustive)
    require(encoded(actual) == LOCK.read_bytes(), "source commitment mismatch")
    return frame, actual


@contextmanager
def toolchain(frame, ledger):
    """Bind the confirmed source list to the exact same SV4 & mirror environment."""
    pair_to_id = {p: key for key, p in r.tasks(frame).items()}
    p = r.project
    before = {
        k: getattr(p, k) for k in ("TASKS", "JOBS", "BUILD", "OUT", "DATA", "Graph")
    }

    def graph(x, y, method):
        task = pair_to_id[x, y]
        g = r.Program(x, y, ledger["programs"][task][method]["ops"])
        require(
            r.sha(g.render().encode()) == ledger["programs"][task][method]["source"],
            "different source before verification",
        )
        return g

    try:
        p.TASKS = r.tasks(frame)
        p.JOBS = tuple(itertools.product(p.TASKS, r.METHODS))
        p.BUILD = BUILD
        p.OUT = OUT
        p.DATA = DATA
        p.Graph = graph
        with p.tool_context():
            yield p
    finally:
        for name, value in before.items():
            setattr(p, name, value)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--issue", action="store_true")
    p.add_argument("--exhaustive", action="store_true")
    p.add_argument("--check-frame", action="store_true")
    args = p.parse_args()
    if args.check_frame:
        require(
            encoded(r.frame()) == digits.SCHEDULE.read_bytes(),
            "recomputed compiler disagreement",
        )
    if args.issue:
        f, seq = model()
        body = freeze(f, seq, True)
        with LOCK.open("xb") as out:
            out.write(encoded(body))
    frame, checked = verify(args.exhaustive)
    with toolchain(frame, checked) as p:
        for key, method in p.JOBS:
            g = p.circuits.Graph(*p.TASKS[key], method)
            require(
                g.render() == p.flow.Graph(*p.TASKS[key], method).render(),
                "different graph binding",
            )
        print(
            len(p.JOBS),
            "programs",
            len(
                {
                    t["source"]
                    for forms in checked["programs"].values()
                    for t in forms.values()
                }
            ),
            "distinct sources",
            hashfile(LOCK),
        )
