"""Rebuild filter placements from the raw jobs, including the supply-port checks.

The forecast and both original interrupted jobs predate these projections.
No router or downloaded executable is run by this reader.
"""

import argparse
import json
from datetime import datetime

from asic.recurrence import archives
from benchmark.product import io
from manufacturing.records import tree

from .. import engine
from ..program import canonical, need
from . import admit, partial, place, rig
from . import evidence as E
from . import frame as F

# Both commits have identical forecast, runner, mapper, clock and filter bytes.
REVISIONS = {
    "a": "db9c684a2af69ff966ba523dffdd95bfd0233c04",
    "e": "89fecfadfda97737bedf1e3918eaf74b70c4126c",
}
FROZEN_AT = "2026-12-26T15:33:53+00:00"


def differences(first, again):
    """Retain any repeated-run difference at the smallest named field."""

    def walk(a, b, key):
        if a == b:
            return []
        if type(a) is dict and type(b) is dict:
            result = []
            for k in sorted(a.keys() | b.keys()):
                name = key + "." + k
                if k not in a or k not in b:
                    result.append(name)
                else:
                    result.extend(walk(a[k], b[k], name))
            return result
        return [key]

    return walk(first, again, "trial")


def validate(phase, doc, book):
    rows = E.validate(phase, doc, book)
    meta = doc["receipt"]["manifest"]
    need(
        meta["head_sha"] == REVISIONS["a" if phase in "abcd" else "e"]
        and datetime.fromisoformat(meta["created_at"])
        > datetime.fromisoformat(FROZEN_AT)
        and doc["producer"] == place.producer(),
        "revision, program or ordering",
    )
    prior = doc["interruption"]
    if phase in partial.PINS:
        j = next(iter(F.jobs(phase)))
        need(
            prior["job"] == j
            and prior["pin"] == partial.PINS[phase]
            and prior["original"]["map"] == book["screen"][j]["map"]
            and prior["differences"] == differences(prior["original"], rows[j]),
            "partial comparison",
        )
        E.routed_entry(prior["original"], book["screen"][j])
    else:
        need(prior is None, "unexpected earlier observation")
    return rows


def recompute(phase, book, fetch):
    pin = E.index(E.PLACED)[phase]["pin"]
    if fetch:
        tree(pin["commit"], True)
    receipt, files = archives.seal(pin["run"], pin["commit"], rig.stage(phase))
    tools = json.loads(files.pop(rig.PREFIX + "tools.json"))
    E.verify_receipt(phase, receipt, tools)
    results = {}
    for n, j in enumerate(F.jobs(phase), 1):
        before = book["screen"][j]
        stamp, body = io.decode(phase, j, files.pop(rig.PREFIX + j + ".json"))
        need(
            stamp["input"] == before["source"]
            and json.loads(body["producer.json"]) == place.producer(),
            "wrong source",
        )
        err = stamp["error"]
        if err is None:
            results[j] = place.inspect(phase, j, body, before)
        else:
            need(isinstance(err, str) and err, "invalid tool failure")
            results[j] = {
                "source": before["source"],
                "issues": ["tool failure"],
                "error": err,
            }
        if n % 20 == 0:
            print(phase, n, "verified report sets", flush=True)
    need(not files, "extra payload")
    comparison = None
    if phase in partial.PINS:
        job, past = partial.read(phase, book, fetch)
        comparison = {
            "job": job,
            "pin": partial.PINS[phase],
            "original": past,
            "differences": differences(past, results[job]),
        }
        print(
            phase, "interrupted job comparison", comparison["differences"], flush=True
        )
    data = {
        "schema": "sv-filter-replay-v1",
        "phase": phase,
        "physical": False,
        "approved": False,
        "tools": tools,
        "producer": place.producer(),
        "receipt": receipt,
        "results": results,
        "interruption": comparison,
    }
    validate(phase, data, book)
    return data


def read(phase, book):
    doc = admit.local(E.PLACED, phase, book)
    validate(phase, doc, book)
    return doc


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--fetch",
        action="store_true",
        help="retrieve all raw reports and verify compact records",
    )
    cli.add_argument(
        "--raw", action="store_true", help="reconstruct with local Git objects"
    )
    cli.add_argument(
        "--export",
        action="store_true",
        help="write to a fresh build/sparse/records folder",
    )
    cli.add_argument("--phase", choices=F.ROUTES)
    a = cli.parse_args()
    book = place.frozen()
    if a.export:
        engine.RECORDS.mkdir(parents=True, exist_ok=False)
    for phase in (a.phase,) if a.phase else F.ROUTES:
        if a.fetch or a.raw or a.export:
            doc = recompute(phase, book, a.fetch)
            if a.export:
                with (engine.RECORDS / (phase + ".json")).open("xb") as f:
                    f.write(canonical(doc))
            else:
                need(doc == read(phase, book), "reports differ from the compact replay")
        else:
            doc = read(phase, book)
        failures = {
            k: row["issues"] for k, row in doc["results"].items() if row["issues"]
        }
        print(
            phase,
            len(doc["results"]),
            "circuits",
            len(failures),
            "flagged",
            failures,
            flush=True,
        )


if __name__ == "__main__":
    try:
        main()
    except Exception as err:
        print(
            "::error title=Filter route evidence::",
            type(err).__name__,
            str(err).replace("\n", " ")[:410],
            flush=True,
        )
        raise
