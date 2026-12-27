"""Tie each compact record to a public run, its code, inputs and full raw replay."""

import argparse
import json
import zlib
from datetime import datetime

from asic.recurrence import archives
from benchmark.product import io
from benchmark.product.sources import put
from manufacturing.records import tree

from ...fir.evidence import routed_entry
from ...program import canonical, need, sha
from .. import evidence, route
from ..remaining import archive
from . import place
from .attempts import reconcile
from .predict import HERE

DATA = HERE / "records"
INDEX = DATA / "runs.json"
DECIDED = "2026-12-27T08:02:44Z"


def spec(tag, pin, queue):
    need(
        set(pin) == {"run", "commit", "manifest_sha256", "revision", "committed_at"}
        and datetime.fromisoformat(pin["committed_at"])
        > datetime.fromisoformat(DECIDED),
        "route program must follow the decision",
    )
    return {
        "after": pin["committed_at"],
        "stage": "process-consensus-" + tag,
        "pin": [pin[k] for k in ("run", "commit", "manifest_sha256")],
        "queue": queue,
        "revision": pin["revision"],
        "tools": place.identity(tag, evidence.prior_tools(tag)),
    }


def raw_files(bundle, files, queue, before):
    """Replay the exact remap, layout, connectivity and arithmetic reports."""
    tag = bundle["phase"]
    prefix = evidence.PREFIX
    need(
        files.pop(prefix + "tools.json") == canonical(bundle["tools"])
        and files.pop(prefix + "summary.json") == canonical(bundle["results"]),
        "changed source report",
    )
    for i, (job, (family, variant, text)) in enumerate(queue.items(), 1):
        head, full = io.decode(tag, job, files.pop(prefix + job + ".json"))
        need(head == {"error": None, "input": sha(text.encode())}, "incomplete input")
        checked = route.inspect(full, family, variant, text, before[job])
        need(
            canonical(checked) == canonical(bundle["results"][job]),
            "raw data disagree " + job,
        )
        if i % 20 == 0:
            print(tag, i, "complete reports", flush=True)
    need(not files, "unmatched report")


def receive(tag, specification, before, capture, raw, fetch):
    run, commit, _ = specification["pin"]
    stage = specification["stage"]
    queue = specification["queue"]
    location = DATA / (tag + ".json.z")
    if fetch:
        tree(commit, True)
    if capture:
        receipt, files = archives.seal(run, commit, stage)
        compact = {
            "physical": False,
            "approved": False,
            "phase": tag,
            "tools": json.loads(files[evidence.PREFIX + "tools.json"]),
            "results": json.loads(files[evidence.PREFIX + "summary.json"]),
            "receipt": receipt,
        }
    else:
        buf = zlib.decompress(location.read_bytes())
        compact = json.loads(buf)
        need(buf == canonical(compact), "noncanonical projection")
    rows = archive.verify(compact, **specification)
    for job, row in rows.items():
        routed_entry(row, before[job])
    if raw or fetch:
        if not capture:
            files = archives.raw(compact["receipt"], stage)
        raw_files(compact, files, queue, before)
    # Release scores only for a complete, single-observation history.
    entry = compact["receipt"]["manifest"]
    observations = {
        (job, facing): side
        for job, row in rows.items()
        for facing, side in row["sides"].items()
    }
    owners = reconcile(queue, [(run, entry["run_attempt"], observations)])
    need(len(owners) == len(queue) * 2, "missing side")
    if capture:
        if not location.exists():
            put(location, zlib.compress(canonical(compact), 9))
        need(
            zlib.decompress(location.read_bytes()) == canonical(compact),
            "changed projection",
        )
    return rows


def inventory(index, batches):
    need(
        set(index) == {"choices", "batches", "attempts", "physical", "approved"}
        and index["physical"] is index["approved"] is False
        and index["choices"] == place.REVISION,
        "campaign identity",
    )
    pins = index["batches"]
    need(set(pins) == set(batches) == set(index["attempts"]), "missing attempt")
    for field in ("run", "commit", "manifest_sha256"):
        need(len({p[field] for p in pins.values()}) == len(batches), "reused batch")
    for tag, p in pins.items():
        # No replacement of a partial result by a successful retry. A new
        # history with earlier outputs requires replay of those sides first.
        need(index["attempts"][tag] == [p["run"]], "additional attempt needs review")
    return pins


def read(*, raw=False, fetch=False, capture=False):
    choices, before = place.load()
    batches = place.partition(choices)
    pins = inventory(json.loads(INDEX.read_bytes()), batches)
    results = {}
    for tag, queue in batches.items():
        request = spec(tag, pins[tag], queue)
        rows = receive(tag, request, before, capture, raw, fetch)
        need(results.keys().isdisjoint(rows), "repeated job")
        results.update(rows)
        if raw or fetch or capture:
            print(tag, len(rows), sha(canonical(rows)), flush=True)
    need(len(results) == 370, "incomplete group")
    return choices, before, results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    _, _, circuits = read(**vars(parser.parse_args()))
    print(
        "Sources",
        len(circuits),
        "flagged",
        [k for k, v in circuits.items() if v["issues"]],
    )
    print("No device data. HOLD.")
