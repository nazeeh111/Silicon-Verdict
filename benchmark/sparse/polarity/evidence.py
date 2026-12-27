"""Small offline projections bound to the archived runs and regenerable from raw files."""

import argparse
import json
import zlib

from asic.recurrence import archives
from benchmark.product import io
from benchmark.product.sources import put
from manufacturing.records import formatted, tree

from .. import choices, lock
from ..fir import evidence as previous
from ..program import HERE, canonical, need, sha
from . import frame as F
from . import synthesis as lab

SOURCE = "070fcc4c2c9e00833c2f314d4c8bb37c92970e68"
PINS = [
    [
        "52029933843",
        "e64d546271e6d5a5c69441505be603089a29c957",
        "aec9ffe43ab139ce368f5a149f39e61b02772a052bf46055425963910ee437c1",
    ],
    [
        "52029954667",
        "d72dafc56816743d977c058ac75e30aa483be30d",
        "86095220a814109b054e16a2240cc3fdb0bc772cc2ff1c82bd18612b89d78346",
    ],
]
RECORDS = F.HOME / "records"
PREFIX = "audit/sparse/records/"


def prior_tools(phase):
    need(sha(choices.PREDICTION) == choices.PIN, "tool provenance")
    old = json.loads(choices.PREDICTION.read_bytes())["tools"]
    return {**old, "engine": sha(HERE / "engine.py"), "phase": phase}


def authenticate(phase, pin, rev, receipt, identity):
    run, commit, digest = pin
    manifest = archives.check(receipt, F.stage(phase))
    expected = {"run": run, "commit": commit, "manifest_sha256": digest}
    need(
        receipt["pin"] == expected
        and sha(formatted(manifest)) == digest
        and manifest["head_sha"] == rev,
        "wrong CI source",
    )
    keys = {PREFIX + k + ".json" for k in ("tools", "summary", *F.group(phase))}
    need(keys == manifest["files"].keys(), "wrong raw report inventory")
    need(
        manifest["files"][PREFIX + "tools.json"] == sha(canonical(identity)),
        "tool record",
    )
    return manifest


def read_rows(phase, pin, rev, expected, doc):
    need(
        doc["phase"] == phase
        and doc["physical"] is doc["approved"] is False
        and doc["tools"] == expected,
        "identity or evidence category",
    )
    m = authenticate(phase, pin, rev, doc["receipt"], doc["tools"])
    rows = doc["results"]
    queue = F.group(phase)
    need(
        rows.keys() == queue.keys()
        and sha(canonical(rows)) == m["files"][PREFIX + "summary.json"],
        "partial or edited projection",
    )
    for job, (i, v, source) in queue.items():
        row = rows[job]
        need(
            row["source"] == lock.digest(source) == F.frozen()[0]["sources"][job]
            and (row["family"], row["variant"]) == (i, v),
            "changed task",
        )
    return rows


def raw(phase, pin, rev, expected, fetch):
    run, commit, _ = pin
    if fetch:
        tree(commit, True)
    receipt, entries = archives.seal(run, commit, F.stage(phase))
    authenticate(phase, pin, rev, receipt, expected)
    need(entries.pop(PREFIX + "tools.json") == canonical(expected), "tool mismatch")
    rows = entries.pop(PREFIX + "summary.json")
    doc = {
        "phase": phase,
        "receipt": receipt,
        "tools": expected,
        "results": json.loads(rows),
        "physical": False,
        "approved": False,
    }
    need(canonical(doc["results"]) == rows, "noncanonical projection")
    return doc, entries


def store(phase, doc):
    put(RECORDS / (phase + ".json.z"), zlib.compress(canonical(doc), 9))


def load(phase):
    data = zlib.decompress((RECORDS / (phase + ".json.z")).read_bytes())
    doc = json.loads(data)
    need(canonical(doc) == data, "compact record")
    return doc


def verify_mapping(phase, doc):
    pin = PINS[F.MAP.index(phase)]
    rows = read_rows(phase, pin, SOURCE, lab.identity(phase, prior_tools(phase)), doc)
    for row in rows.values():
        previous.map_entry(row)
    return rows


def recheck(phase, entries, rows, reader):
    for n, (j, spec) in enumerate(F.group(phase).items(), 1):
        header, files = io.decode(phase, j, entries.pop(PREFIX + j + ".json"))
        need(
            header == {"input": rows[j]["source"], "error": None},
            "wrong job or tool failure",
        )
        need(canonical(reader(files, *spec)) == canonical(rows[j]), "raw replay " + j)
        if n % 10 == 0:
            print(phase, n, "replayed", flush=True)
    need(not entries, "unaccounted input")


def mapping(phase, fetch=False, capture=False):
    pin = PINS[F.MAP.index(phase)]
    tools = lab.identity(phase, prior_tools(phase))
    doc, entries = raw(phase, pin, SOURCE, tools, fetch)
    rows = verify_mapping(phase, doc)
    if capture:
        store(phase, doc)
    need(doc == load(phase), "changed reports")
    recheck(phase, entries, rows, lab.inspect)
    print(phase, sha(canonical(rows)), "all words, all inputs", flush=True)


def screen():
    rows = {}
    for phase in F.MAP:
        batch = verify_mapping(phase, load(phase))
        need(not rows.keys() & batch.keys(), "duplicate task")
        rows.update(batch)
    need(rows.keys() == F.frozen()[1].keys(), "lost filter")
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--part", choices=F.MAP)
    args = cli.parse_args()
    if args.raw or args.fetch or args.capture:
        for phase in (args.part,) if args.part else F.MAP:
            mapping(phase, args.fetch, args.capture)
    else:
        print(len(screen()), "verified source and map rows. No timing claim.")
