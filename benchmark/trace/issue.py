"""Create and check the immutable graph roster before any comparison route."""

import argparse
import json
from collections import Counter

from manufacturing.records import digest, formatted, require

from . import blocks, model

HERE = model.ROOT
OUT = HERE / "roster.json"
LOCK = "aeb81a7e00c5baef0692f1ee39dea501e17b44b50f1f81888ef23a088976b917"
LEVELS = {
    "add": (17, 33, 49, 65),
    "sub": (19, 35, 51, 67),
    "cin": (21, 37, 53, 69),
    "addsub": (23, 39, 55, 71),
    "fir3": (10, 18, 26, 34),
    "fir5": (14, 22, 30, 38),
}
POOL = tuple((n, k) for k, group in LEVELS.items() for n in group)
ALL = (*model.TEST, *POOL)


def key(n, op):
    return f"{op}-{n:02d}"


def label(n, op):
    return digest(("sv-trace-2026-1/" + key(n, op)).encode())


def arms():
    return {
        key(n, k)
        for k, group in LEVELS.items()
        for n in sorted(group, key=lambda w: label(w, k))[:2]
    }


def cell(n, op, cached=None):
    picks, _ = model.select(n, op if op in ("add", "sub", "cin", "addsub") else "add")
    picks["stagger"] = blocks.sparse(n)
    result = {}
    first = {}
    for k in blocks.METHODS:
        g = picks[k]
        rtl = blocks.rtl(n, op, g)
        sha = digest(rtl.encode())
        base = first.setdefault(sha, k)
        row = {"method": k, "operation": op, "width": n, "sha256": sha, "graph": g}
        upstream = {}
        if cached is not None and k in model.METHODS:
            release = cached[sha]
            require(
                release["n"] == n and release["op"] == op, "width or opcode mismatch"
            )
            upstream = {
                c: release[c] for c in ("area", "slack_ns", "sat") if c in release
            }
        result[k] = {"task": row, "alias": base, "upstream": upstream}
    return {
        "width": n,
        "operation": op,
        "controls": bool(blocks.spec(n, op)),
        "population": "prior"
        if (n, op) in model.TEST
        else "reference"
        if key(n, op) in arms()
        else "reserve",
        "draw": label(n, op),
        "unique": len(first),
        "decisions": result,
    }


def ledger():
    model.locked()
    known = {
        d["sha"]: d
        for d in map(json.loads, (model.UP / "test.jsonl").read_bytes().splitlines())
    }
    require(
        len(known) == 145
        and len(POOL) == len({n for n, k in POOL}) == 24
        and not {n for n, k in POOL}.intersection(
            set(model.TRAIN) | {n for n, k in model.TEST}
        ),
        "task overlap",
    )
    tasks = {}
    for n, op in ALL:
        group = cell(n, op, known if (n, op) in model.TEST else None)
        tasks[key(n, op)] = group
        print(
            key(n, op),
            group["population"],
            group["unique"],
            "distinct sources",
            flush=True,
        )
    require(
        len(tasks) == 38
        and {k for k, v in tasks.items() if v["population"] == "reference"}
        == arms(),
        "missing task",
    )
    return {
        "schema": "sv-trace-transfer-1",
        "physical": False,
        "approved": False,
        "training_admission": False,
        "plan": digest((HERE / "protocol.md").read_bytes()),
        "weights": model.WEIGHT,
        "trace_source": model.PIN,
        "source": {
            n: digest((HERE / n).read_bytes()) for n in ("blocks.py", "model.py")
        },
        "methods": list(blocks.METHODS),
        "tasks": tasks,
    }


def validate(doc):
    require(
        doc["plan"] == digest((HERE / "protocol.md").read_bytes())
        and doc["weights"] == model.WEIGHT
        and doc["source"]
        == {n: digest((HERE / n).read_bytes()) for n in ("blocks.py", "model.py")}
        and doc["methods"] == list(blocks.METHODS)
        and doc["trace_source"] == model.PIN
        and doc["physical"] is doc["approved"] is doc["training_admission"] is False,
        "roster basis",
    )
    require(set(doc["tasks"]) == {key(n, k) for n, k in ALL}, "unrecognized tasks")
    qty = Counter()
    for tag, data in doc["tasks"].items():
        n, op = data["width"], data["operation"]
        require(
            tag == key(n, op)
            and data["draw"] == label(n, op)
            and data["population"]
            == (
                "prior"
                if (n, op) in model.TEST
                else "reference"
                if tag in arms()
                else "reserve"
            ),
            "sample label",
        )
        seen = {}
        require(set(data["decisions"]) == set(blocks.METHODS), "methods")
        for m in blocks.METHODS:
            row = data["decisions"][m]
            t = row["task"]
            sha = digest(blocks.rtl(n, op, t["graph"]).encode())
            require(
                t["method"] == m
                and t["width"] == n
                and t["operation"] == op
                and t["sha256"] == sha
                and row["alias"] == seen.setdefault(sha, m),
                "program or alias drift",
            )
        require(len(seen) == data["unique"], "count")
        qty[data["population"]] += len(seen)
    return dict(qty)


def read():
    raw = OUT.read_bytes()
    require(LOCK and digest(raw) == LOCK, "unregistered comparison")
    value = json.loads(raw)
    validate(value)
    return value


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--record", action="store_true")
    args.add_argument("--generate", action="store_true")
    a = args.parse_args()
    if a.record or a.generate:
        doc = ledger()
        body = formatted(doc)
        if a.record:
            require(LOCK is None, "closed roster")
            with OUT.open("xb") as f:
                f.write(body)
        require(body == OUT.read_bytes(), "different model decisions")
    else:
        doc = read()
    print("ROSTER", digest(OUT.read_bytes()), validate(doc))
