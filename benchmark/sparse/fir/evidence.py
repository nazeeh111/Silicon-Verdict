"""Reconstruct all input and output checks from exact public job archives.

One archive at a time. A successful workflow status on its own is insufficient.
The writer targets only a new directory under build/. No external source is
executed by this reader.
"""

import argparse
import hashlib
import json
import zlib
from functools import lru_cache

from asic.recurrence import archives
from benchmark.product import io
from manufacturing.records import formatted, tree

from .. import choices, engine, lock, reports
from ..program import HERE, canonical, need, sha
from . import domain as D
from . import frame as F
from . import rig

DEST = F.HERE / "records"
MAPS = "maps"
PLACED = "placed"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def part(phase):
    need(phase in F.MAPS + F.ROUTES, "unknown partition")
    return MAPS if phase in F.MAPS else PLACED


@lru_cache(None)
def index(name):
    path = F.HERE / (name + ".json")
    data = json.loads(path.read_bytes())
    parts = F.MAPS if name == MAPS else F.ROUTES
    need(
        data["schema"] == "sv-four-tap-receipts-v1"
        and data["plan"] == F.PLAN
        and data["frame"] == rig.FRAME_SHA == sha(F.FRAME)
        and tuple(sorted(data["batches"])) == parts
        and len({v["pin"]["run"] for v in data["batches"].values()}) == len(parts)
        and data["physical"] is data["approved"] is False
        and canonical(data) == path.read_bytes(),
        "wrong study receipts",
    )
    return data["batches"]


@lru_cache(None)
def toolchain(phase):
    # Exact versions and cell, constraint, pin and parasitic files of the
    # previous compressor experiment. The FIR identity adds its own frame.
    need(sha(choices.PREDICTION) == choices.PIN, "prior tools record")
    old = json.loads(choices.PREDICTION.read_bytes())["tools"]
    return rig.identity(phase, {**old, "engine": sha(HERE / "engine.py")})


def verify_receipt(phase, receipt, tools):
    pin = index(part(phase))[phase]
    m = archives.check(receipt, rig.stage(phase))
    need(
        receipt["pin"] == pin["pin"]
        and m["head_sha"] == pin["source"]
        and digest(formatted(m)) == pin["pin"]["manifest_sha256"],
        "evidence identity",
    )
    need(
        set(m["files"]) == {rig.PREFIX + j + ".json" for j in ("tools", *F.jobs(phase))}
        and tools == toolchain(phase)
        and digest(canonical(tools)) == m["files"][rig.PREFIX + "tools.json"],
        "reports, recipe or tool drift",
    )
    return m


def certify(record, edges):
    need(
        record["edges"] == edges
        and record["words"] == D.WORDS
        and record["and_nodes"] > 0
        and all(
            len(record[k]) == 64 and int(record[k], 16) >= 0 for k in ("truth", "graph")
        ),
        "partial proof",
    )
    return record["truth"]


def map_entry(row):
    need(
        row["proof"] is True
        and row["logic"]["frame"] == F.inputs()[0]["transition_sha256"]
        and certify(row["domain"]["rtl"], 0) == certify(row["domain"]["mapped"], 2)
        and len(row["map"]) == 64,
        "simulation or equivalence",
    )
    choices.stage_metrics(row)


def routed_entry(row, prior):
    need(
        row["map"] == prior["map"]
        and row["source"] == prior["source"]
        and set(row["sides"]) == set(engine.SIDES),
        "remapped or missing placement",
    )
    found = []
    for side in engine.SIDES:
        result = row["sides"][side]
        need(
            certify(result["domain"], 2) == prior["domain"]["mapped"]["truth"],
            "different function",
        )
        clock = result["clock"]
        need(
            clock["sinks"] == sum(clock["clock_depth"].values()) == 34
            and clock["branches"] > 0
            and 0 < clock["root_fanout"] <= clock["max_fanout"]
            and clock["dummy"] == 0
            and set(clock["violations"]) == set(engine.asic.LIBS),
            "clock distribution",
        )
        for corner in engine.asic.LIBS:
            view = result["views"][corner]
            need(
                len(clock["violations"][corner]) == view["limit_violations"]
                and all(
                    type(t) is int
                    and pin.startswith("bankX")
                    and pin[5:].isdigit()
                    and 0 <= int(pin[5:]) < 24
                    for kind in ("setup", "hold")
                    for t, pin in view[kind]
                ),
                "clock limits or endpoint",
            )
        flags = reports.issues(result)
        need(result["issues"] == flags, "hidden electrical issue")
        found.extend(side + "-" + v for v in flags)
    need(row["issues"] == found, "changed qualification")


def validate(phase, doc, forecast=None):
    placed = part(phase) == PLACED
    need(
        doc["schema"] == "sv-filter-replay-v1"
        and doc["physical"] is doc["approved"] is False
        and doc["phase"] == phase
        and placed == (forecast is not None),
        "batch identity",
    )
    m = verify_receipt(phase, doc["receipt"], doc["tools"])
    if placed:
        need(
            m["created_at"]
            > max(h["manifest"]["updated_at"] for h in forecast["receipts"].values())
            and doc["tools"]["predictions"] == sha(F.PREDICTION),
            "routed before mapping or prediction",
        )
    rows = doc["results"]
    need(rows.keys() == F.jobs(phase).keys(), "lost circuit")
    for j, (i, v, code) in F.jobs(phase).items():
        r = rows[j]
        need(
            r["source"] == lock.digest(code) == F.inputs()[0]["sources"][j],
            "source changed",
        )
        if "error" in r:
            need(
                r["issues"] == ["tool failure"] and r["error"] and "sides" not in r,
                "error handling",
            )
            continue
        need((r["family"], r["variant"]) == (i, v), "filter identity")
        if placed:
            routed_entry(r, forecast["screen"][j])
        else:
            map_entry(r)
    return rows


def recover(phase, fetch=False):
    p = index(part(phase))[phase]["pin"]
    if fetch:
        tree(p["commit"], True)
    receipt, files = archives.seal(p["run"], p["commit"], rig.stage(phase))
    tools = json.loads(files[rig.PREFIX + "tools.json"])
    verify_receipt(phase, receipt, tools)
    results = {}
    for idx, (j, (i, v, code)) in enumerate(F.jobs(phase).items(), 1):
        meta, raw = io.decode(phase, j, files.pop(rig.PREFIX + j + ".json"))
        need(meta["input"] == lock.digest(code), "input bytes")
        if meta["error"] is None:
            results[j] = rig.inspect(phase, j, raw)
        else:
            need(
                isinstance(meta["error"], str) and meta["error"], "invalid error record"
            )
            results[j] = {
                "source": meta["input"],
                "error": meta["error"],
                "issues": ["tool failure"],
            }
        if not idx % 20:
            print(phase, idx, "full reports replayed", flush=True)
    return {
        "schema": "sv-filter-replay-v1",
        "phase": phase,
        "physical": False,
        "approved": False,
        "receipt": receipt,
        "tools": tools,
        "results": results,
    }


def read(phase, forecast=None, folder=DEST):
    payload = zlib.decompress((folder / (phase + ".json.z")).read_bytes())
    doc = json.loads(payload)
    need(canonical(doc) == payload, "noncanonical records")
    validate(phase, doc, forecast)
    return doc


def replay(phase, forecast, fetch, output=None):
    doc = recover(phase, fetch)
    rows = validate(phase, doc, forecast)
    if output is not None:
        with (output / (phase + ".json")).open("xb") as f:
            f.write(canonical(doc))
    else:
        need(doc == read(phase, forecast), "different compact projection")
    errors = {j: r.get("issues") for j, r in rows.items() if r.get("issues")}
    print(
        phase,
        len(rows),
        "records",
        errors,
        "digest",
        digest(canonical(doc)),
        flush=True,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("collection", choices=[MAPS, PLACED, *F.MAPS, *F.ROUTES])
    p.add_argument("--fetch", action="store_true")
    p.add_argument(
        "--export",
        action="store_true",
        help="emit compact JSON under build/sparse/records",
    )
    args = p.parse_args()
    phases = {MAPS: F.MAPS, PLACED: F.ROUTES}.get(args.collection, (args.collection,))
    forecast = None
    if part(phases[0]) == PLACED:
        from . import forecast as saved

        forecast = saved.check()
    output = engine.RECORDS if args.export else None
    if output:
        output.mkdir(exist_ok=False, parents=True)
    for phase in phases:
        replay(phase, forecast, args.fetch, output)


if __name__ == "__main__":
    main()
