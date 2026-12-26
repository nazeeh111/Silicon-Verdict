"""Restore only the archived projections and verify their parent evidence.

Read manifests and data only. This importer never runs files downloaded from
the public jobs. The full replay in evidence.py works without the projections.
"""

import argparse
import json
import zlib
from pathlib import Path

from asic.recurrence import archives
from manufacturing.records import tree

from ..program import canonical, need
from . import evidence as E
from . import frame as F
from . import rig


def recover(group, run, commit, revision, stage, fetch=False):
    if fetch:
        tree(commit, True)
    receipt, files = archives.seal(run, commit, stage)
    manifest = archives.check(receipt, stage)
    need(manifest["head_sha"] == revision, "unrecognized replay source")
    phases = F.MAPS if group == E.MAPS else F.ROUTES
    need(
        set(files) == {rig.PREFIX + phase + ".json" for phase in phases},
        "wrong batch set",
    )
    return receipt, files


def admit(group, receipt, files, reference=None, *, folder=E.DEST):
    name = folder / (group + "-replay.json")
    products = {name: canonical(receipt)}
    for phase in F.MAPS if group == E.MAPS else F.ROUTES:
        file = rig.PREFIX + phase + ".json"
        data = files[file]
        need(E.digest(data) == receipt["manifest"]["files"][file], "projection hash")
        doc = json.loads(data)
        need(canonical(doc) == data, "canonical projection")
        rows = E.validate(phase, doc, reference)
        issues = {j: r["issues"] for j, r in rows.items() if r.get("issues")}
        print(phase, len(rows), "records", len(issues), "flagged", flush=True)
        for j, flags in issues.items():
            print(j, flags, rows[j].get("error", "")[:300], flush=True)
        products[folder / (phase + ".json.z")] = zlib.compress(data, 9)
    folder.mkdir(parents=True, exist_ok=True)
    for f, body in products.items():
        need(
            not f.exists()
            or (
                f.read_bytes() == body
                if f == name
                else zlib.decompress(f.read_bytes()) == zlib.decompress(body)
            ),
            "different retained file " + f.name,
        )
    for f, body in products.items():
        if not f.exists():
            with f.open("xb") as stream:
                stream.write(body)
    return sum(f.stat().st_size for f in products)


def local(group, phase, reference=None, *, folder=E.DEST):
    need(group == E.part(phase), "wrong record type")
    doc = E.read(phase, reference, folder)
    rec = json.loads((folder / (group + "-replay.json")).read_bytes())
    stage = {E.MAPS: "process-fir-screen", E.PLACED: "process-fir-verify"}[group]
    manifest = archives.check(rec, stage)
    need(
        E.digest(E.formatted(manifest)) == rec["pin"]["manifest_sha256"]
        and manifest["files"][rig.PREFIX + phase + ".json"] == E.digest(canonical(doc)),
        "different replay record",
    )
    return doc


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("group", choices=[E.MAPS, E.PLACED])
    p.add_argument("run")
    p.add_argument("commit")
    p.add_argument("revision")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--folder", type=Path, default=E.DEST)
    a = p.parse_args()
    stage = {E.MAPS: "process-fir-screen", E.PLACED: "process-fir-verify"}[a.group]
    doc, files = recover(a.group, a.run, a.commit, a.revision, stage, a.fetch)
    reference = None
    if a.group == E.PLACED:
        from . import forecast

        reference = forecast.check()
    print(doc["pin"], flush=True)
    n = admit(a.group, doc, files, reference, folder=a.folder)
    print("Retained", n, "bytes", flush=True)


if __name__ == "__main__":
    main()
