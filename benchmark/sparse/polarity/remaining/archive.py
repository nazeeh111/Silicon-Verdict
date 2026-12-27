"""Authenticate a complete public job before using its compact tables."""

import json
import zlib
from datetime import datetime

from asic.recurrence import archives
from benchmark.product import io
from benchmark.product.sources import put
from manufacturing.records import formatted, tree

from ...program import canonical, need, sha
from .. import evidence as old
from . import population as P

DEST = P.HOME / "records"


def verify(data, *, stage, revision, pin, queue, tools, after):
    run, commit, digest = pin
    receipt = data["receipt"]
    meta = archives.check(receipt, stage)
    need(
        receipt["pin"] == {"run": run, "commit": commit, "manifest_sha256": digest}
        and sha(formatted(meta)) == digest
        and meta["head_sha"] == revision
        and datetime.fromisoformat(meta["created_at"]) > datetime.fromisoformat(after),
        "source or time",
    )
    need(
        data["tools"] == tools
        and tools["phase"] == data["phase"]
        and data["physical"] is data["approved"] is False,
        "study identity",
    )
    entries = meta["files"]
    rows = data["results"]
    need(
        set(entries) == {old.PREFIX + k + ".json" for k in ("summary", "tools", *queue)}
        and entries[old.PREFIX + "tools.json"] == sha(canonical(tools))
        and entries[old.PREFIX + "summary.json"] == sha(canonical(rows)),
        "evidence inventory",
    )
    need(queue.keys() == rows.keys(), "incomplete group")
    for key, (i, v, code) in queue.items():
        row = rows[key]
        need(
            row["source"] == sha(code.encode())
            and (row["family"], row["variant"]) == (i, v),
            "circuit identity",
        )
    return rows


def use(spec, *, fetch=False, capture=False, raw=False, inspect=None):
    phase = spec["tools"]["phase"]
    dest = DEST / (phase + ".json.z")
    if capture or raw or fetch:
        run, commit, _ = spec["pin"]
        if fetch:
            tree(commit, True)
        receipt, files = archives.seal(run, commit, spec["stage"])
        tools = files.pop(old.PREFIX + "tools.json")
        summary = files.pop(old.PREFIX + "summary.json")
        data = {
            "physical": False,
            "approved": False,
            "phase": phase,
            "tools": json.loads(tools),
            "results": json.loads(summary),
            "receipt": receipt,
        }
        rows = verify(data, **spec)
        if raw or fetch:
            need(inspect is not None, "no raw verifier")
            for n, (job, (i, v, text)) in enumerate(spec["queue"].items(), 1):
                header, values = io.decode(
                    phase, job, files.pop(old.PREFIX + job + ".json")
                )
                need(
                    header == {"error": None, "input": sha(text.encode())},
                    "signed execution",
                )
                need(
                    canonical(rows[job]) == canonical(inspect(values, i, v, text)),
                    "wrong raw summary " + job,
                )
                if not n % 20:
                    print(phase, n, "raw sets", flush=True)
            need(not files, "unused raw records")
        if capture:
            put(dest, zlib.compress(canonical(data), 9))
        need(
            zlib.decompress(dest.read_bytes()) == canonical(data),
            "changed local projection",
        )
    buf = zlib.decompress(dest.read_bytes())
    data = json.loads(buf)
    need(buf == canonical(data), "projection format")
    return verify(data, **spec)
