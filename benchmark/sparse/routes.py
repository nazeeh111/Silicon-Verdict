"""Recover complete physical-design jobs. Retain original exclusions alongside the pin audit."""

import argparse
import hashlib
import json
import zlib
from collections import Counter

from asic.recurrence import archives
from benchmark.product import io

from . import choices, engine, leaves, lock, reports
from .program import HERE, canonical, need, sha

ROOT = HERE / "records" / "layout"
INDEX = ROOT / "index.json"
MAX = 8 << 20


def name(p):
    need(type(p) is int and 0 <= p < 4, "group")
    return f"route{p}"


def conditions(receipt, p, tools, predict):
    phase = name(p)
    m = choices.metadata(receipt, phase, tools)
    need(tools == {**predict["tools"], "phase": phase}, "clock or logic recipe drift")
    need(
        m["created_at"] > predict["receipt"]["manifest"]["updated_at"]
        and m["head_sha"] != predict["receipt"]["manifest"]["head_sha"],
        "chronology",
    )
    need(sha(HERE / "clock-loads.md") == leaves.PLAN, "changed annotation policy")
    return m


def extract(p, receipt, files, predict):
    phase = name(p)
    tools = json.loads(files[choices.PREFIX + "tools.json"])
    conditions(receipt, p, tools, predict)
    results = {}
    for label, (_, m, text) in engine.jobs(phase).items():
        info, data = io.decode(phase, label, files[choices.PREFIX + label + ".json"])
        need(info["input"] == lock.digest(text), "proposal drift")
        if info["error"]:
            results[label] = {"error": info["error"], "issues": ["tool failure"]}
            continue
        observation = reports.check(phase, label, data)
        observation["net_audit"] = {
            side: leaves.assess(data, side, report)
            for side, report in observation["sides"].items()
        }
        results[label] = observation
    return {
        "schema": "sv-sparse-layout-1",
        "plan": leaves.ID,
        "predictions": choices.PIN,
        "group": p,
        "physical": False,
        "approved": False,
        "receipt": receipt,
        "tools": tools,
        "results": results,
    }


def validate(doc, p, predict):
    need(
        doc["schema"] == "sv-sparse-layout-1"
        and doc["group"] == p
        and doc["physical"] is doc["approved"] is False
        and doc["plan"] == leaves.ID
        and doc["predictions"] == choices.PIN,
        "evidence class",
    )
    conditions(doc["receipt"], p, doc["tools"], predict)
    jobs = engine.jobs(name(p))
    need(set(doc["results"]) == set(jobs), "missing or unexpected jobs")
    for label, r in doc["results"].items():
        if "error" in r:
            need(bool(r["error"]) and r["issues"] == ["tool failure"], "not a failure")
            continue
        expected = predict["screen"][label]
        need(
            all(r[key] == expected[key] for key in ("map", "source", "p", "mask")),
            "different mapped job",
        )
        need(
            set(r["sides"]) == set(engine.SIDES) == set(r["net_audit"]), "missing side"
        )
        flags = []
        for side in engine.SIDES:
            result = r["sides"][side]
            audit = r["net_audit"][side]
            original = reports.issues(result)
            need(result["issues"] == original, "unreported exception")
            flags.extend(side + "-" + x for x in original)
            if "reason" in audit:
                need("clock-load-audit" in audit["issues"], "missing rejection")
            else:
                need(
                    sorted(k + "/Y" for k in audit["paths"])
                    == sorted(k for k in audit["exceptions"] if k not in ("VSS", "VDD"))
                    and all(
                        len(path) >= 2
                        and len(set(path)) == len(path)
                        and path[-1] == "clk"
                        for path in audit["paths"].values()
                    ),
                    "clock paths",
                )
                need(
                    audit["issues"]
                    == [
                        x
                        for x in original
                        if x
                        not in ("sta_exceptions", "tt-signal", "ss-signal", "ff-signal")
                    ],
                    "unrelated timing exception",
                )
        need(r["issues"] == flags, "original rule changed")
    return doc


def admit(p, run, rev):
    phase = name(p)
    predict = choices.read()
    receipt, files = archives.seal(run, rev, "process-sparse-" + phase)
    result = validate(extract(p, receipt, files, predict), p, predict)
    payload = canonical(result)
    need(len(payload) < MAX, "unexpected projection size")
    ROOT.mkdir(exist_ok=True, parents=True)
    idx = json.loads(INDEX.read_bytes()) if INDEX.exists() else {}
    path = ROOT / (phase + ".json.z")
    need(not path.exists() and phase not in idx, "will not overwrite")
    with path.open("xb") as f:
        f.write(zlib.compress(payload, 9))
    idx[phase] = {
        "pin": receipt["pin"],
        "source": receipt["manifest"]["head_sha"],
        "digest": hashlib.sha256(payload).hexdigest(),
        "size": len(payload),
    }
    INDEX.write_bytes((json.dumps(idx, indent=2, sort_keys=True) + "\n").encode())
    return result


def read(p, predict, raw=False, fetch=False):
    phase = name(p)
    need(not fetch or raw, "add --raw")
    meta = json.loads(INDEX.read_bytes())[phase]
    z = zlib.decompressobj()
    data = z.decompress((ROOT / (phase + ".json.z")).read_bytes(), MAX)
    need(
        z.eof
        and not z.unused_data
        and len(data) == meta["size"]
        and hashlib.sha256(data).hexdigest() == meta["digest"],
        "changed projection",
    )
    doc = validate(json.loads(data), p, predict)
    receipt = doc["receipt"]
    need(
        receipt["pin"] == meta["pin"]
        and receipt["manifest"]["head_sha"] == meta["source"]
        and canonical(doc) == data,
        "origin",
    )
    if raw:
        items = archives.raw(receipt, "process-sparse-" + phase, fetch)
        need(
            canonical(extract(p, receipt, items, predict)) == data,
            "raw report disagreement",
        )
    return doc


def describe(doc):
    records = doc["results"]
    original = Counter()
    second = Counter()
    for r in records.values():
        original.update(r["issues"])
        for v in r.get("net_audit", {}).values():
            second.update(v["issues"])
    print("group", doc["group"], len(records), "jobs, original flags", dict(original))
    print("net review", dict(second))
    print(
        "qualified designs",
        sum(not r["issues"] for r in records.values()),
        sum(
            "error" not in r and all(not v["issues"] for v in r["net_audit"].values())
            for r in records.values()
        ),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("p", nargs="?", type=int, choices=range(4))
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--admit", nargs=2, help=argparse.SUPPRESS)
    args = cli.parse_args()
    if args.admit:
        admit(args.p, *args.admit)
    predict = choices.read()
    for p in range(4) if args.p is None else [args.p]:
        describe(read(p, predict, args.raw, args.fetch))
