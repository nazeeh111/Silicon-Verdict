"""Verify both orientations of every accumulator against the earlier public freeze."""

import argparse
import hashlib
import json
import zlib
from pathlib import Path

from asic.recurrence import archives
from benchmark.product import io

from .. import choices, engine, reports
from ..program import canonical, need, sha
from . import forecast as prior
from . import frame as F
from . import rig

REGISTERED = "cb553b0fd4b65b3f2824a6cedb12e2eb58763729"
PRODUCER = "d76a61110a0aa079a4ae72590bd556bdb32fddd6"
FROZEN = "cead20d4c4c6ee3e2b319f315a083e6cb1014e9a168c4eab154e4215a14fbd96"
PREDICTION = "9dc5118841f5abc2917656d632d7233735c1aee954a96ae32168287961d29f34"
ROOT = F.HERE / "records"
INDEX = ROOT / "index.json"
PHASES = ("a", "b", "c")


def stage(key):
    need(key in PHASES, "unexpected partition")
    return "process-sum-" + key


def frozen():
    need(
        sha(prior.PINNED) == FROZEN and sha(F.PREDICTION) == PREDICTION,
        "changed forecast",
    )
    return prior.check()


def review(key, receipt, tools, forecast):
    manifest = prior.review(receipt, tools, key, stage(key))
    need(
        manifest["head_sha"] == PRODUCER
        and manifest["created_at"] > forecast["receipt"]["manifest"]["updated_at"]
        and tools["predictions"] == PREDICTION
        and sha(prior.PINNED) == FROZEN
        and sha(F.PREDICTION) == PREDICTION,
        "placement or prediction provenance",
    )
    return manifest


def reconstruct(key, receipt, files, forecast):
    tools = json.loads(files[choices.PREFIX + "tools.json"])
    m = review(key, receipt, tools, forecast)
    need(
        m["files"] == {k: hashlib.sha256(v).hexdigest() for k, v in files.items()},
        "archive substitution",
    )
    records = {}
    for job in F.jobs(key):
        prior_map = forecast["screen"][job]
        meta, payload = io.decode(key, job, files[choices.PREFIX + job + ".json"])
        need(meta["input"] == prior_map["source"], "source identity")
        if meta["error"] is not None:
            need(
                isinstance(meta["error"], str) and bool(meta["error"]),
                "empty interruption",
            )
            row = {
                "source": meta["input"],
                "error": meta["error"],
                "issues": ["tool failure"],
            }
        else:
            row = rig.inspect(key, job, payload)
        records[job] = row
    return {
        "schema": "sv-four-term-placements-v1",
        "phase": key,
        "source": PRODUCER,
        "predicted_at": REGISTERED,
        "freeze": FROZEN,
        "physical": False,
        "approved": False,
        "receipt": receipt,
        "tools": tools,
        "results": records,
    }


def validate(doc, key, forecast):
    need(
        doc["schema"] == "sv-four-term-placements-v1"
        and doc["phase"] == key
        and doc["source"] == PRODUCER
        and doc["predicted_at"] == REGISTERED
        and doc["freeze"] == FROZEN
        and doc["physical"] is doc["approved"] is False,
        "registration",
    )
    review(key, doc["receipt"], doc["tools"], forecast)
    rows = doc["results"]
    need(rows.keys() == F.jobs(key).keys(), "omitted circuit")
    for job, (p, m, _) in F.jobs(key).items():
        row = rows[job]
        first = forecast["screen"][job]
        need(row["source"] == first["source"], "source")
        if "error" in row:
            need(
                row["issues"] == ["tool failure"]
                and row["error"]
                and "sides" not in row,
                "error handling",
            )
            continue
        need(
            row["map"] == first["map"]
            and row["p"] == p
            and row["mask"] == m
            and set(row["sides"]) == set(engine.SIDES),
            "mapping or side",
        )
        found = []
        for side in engine.SIDES:
            result = row["sides"][side]
            clock = result["clock"]
            banks = 8 * (4 + p) + 10
            need(
                clock["sinks"] == sum(clock["clock_depth"].values()) == banks
                and clock["branches"] > 0
                and 0 < clock["root_fanout"] <= clock["max_fanout"]
                and clock["dummy"] == 0
                and set(clock["violations"]) == set(engine.asic.LIBS),
                "clock tree",
            )
            for corner in engine.asic.LIBS:
                v = result["views"][corner]
                need(
                    len(clock["violations"][corner]) == v["limit_violations"]
                    and all(
                        type(t) is int
                        and pin.startswith("bankX")
                        and pin[5:].isdigit()
                        and 0 <= int(pin[5:]) < banks - 10
                        for kind in ("setup", "hold")
                        for t, pin in v[kind]
                    ),
                    "clock limits or endpoint",
                )
            flags = reports.issues(result)
            need(result["issues"] == flags, "hidden electrical issue")
            found.extend(side + "-" + v for v in flags)
        need(row["issues"] == found, "changed exclusion")
    return rows


def store(key, run, commit, folder):
    forecast = frozen()
    receipt, files = archives.seal(run, commit, stage(key))
    doc = reconstruct(key, receipt, files, forecast)
    validate(doc, key, forecast)
    folder.mkdir(exist_ok=True, parents=True)
    body = canonical(doc)
    wrapped = zlib.compress(body, 9)
    need(zlib.decompress(wrapped) == body, "compression failure")
    with (folder / (key + ".json.z")).open("xb") as stream:
        stream.write(wrapped)
    print(
        key, receipt["pin"], len(wrapped), hashlib.sha256(body).hexdigest(), flush=True
    )
    describe(key, doc["results"])


def read(key, forecast, *, raw=False, fetch=False, folder=ROOT):
    need(key in PHASES and (not fetch or raw), "unknown settings")
    entry = json.loads((folder / "index.json").read_bytes())[key]
    data = zlib.decompress((folder / (key + ".json.z")).read_bytes())
    need(hashlib.sha256(data).hexdigest() == entry["sha256"], "changed projection")
    doc = json.loads(data)
    need(
        canonical(doc) == data and doc["receipt"]["pin"] == entry["pin"],
        "changed receipt",
    )
    rows = validate(doc, key, forecast)
    if raw:
        receipt = doc["receipt"]
        files = archives.raw(receipt, stage(key), fetch)
        need(
            reconstruct(key, receipt, files, forecast) == doc,
            "fresh extraction differs",
        )
    return rows


def index(folder):
    forecast = frozen()
    manifest = {}
    for key in PHASES:
        payload = zlib.decompress((folder / (key + ".json.z")).read_bytes())
        doc = json.loads(payload)
        validate(doc, key, forecast)
        manifest[key] = {
            "sha256": hashlib.sha256(payload).hexdigest(),
            "pin": doc["receipt"]["pin"],
        }
    need(len({v["pin"]["run"] for v in manifest.values()}) == 3, "duplicate archive")
    with (folder / "index.json").open("xb") as stream:
        stream.write(canonical(manifest))


def describe(key, rows):
    good = sum(not r["issues"] for r in rows.values())
    print(key, good, "complete jobs of", len(rows), flush=True)
    for name, r in rows.items():
        if r["issues"]:
            print(name, r["issues"], r.get("error", "")[:190], flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument(
        "--record", nargs=3, metavar=("BATCH", "RUN", "COMMIT"), help=argparse.SUPPRESS
    )
    cli.add_argument("--index", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--folder", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = cli.parse_args()
    if args.record:
        store(*args.record, args.folder)
    else:
        if args.index:
            index(args.folder)
        f = frozen()
        for key in PHASES:
            describe(
                key, read(key, f, raw=args.raw, fetch=args.fetch, folder=args.folder)
            )
