"""Recheck the public run identities, logical state map and selected delivery bytes."""

import json
import re
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import collect, stage, wires
from . import delivery as d

RUNS = {
    "carrytile-f0": 52393330512,
    "carrytile-f8": 52393803250,
    "carrytile-f32": 52394052713,
    "carryfliptile-f0": 52393749457,
    "carryfliptile-f8": 52393923700,
    "carryfliptile-f32": 52394157130,
}
LOCK = stage.HERE / "artifacts.json"


def match(mode, report, blob, inputs):
    stage.split(mode)
    provenance = report["run_data"]
    require(
        provenance["run"] == RUNS[mode]
        and provenance["mode"] == mode
        and provenance["sha"] == collect.SOURCE
        and provenance["freeze"] == d.FREEZE,
        "different job",
    )
    require(digest(blob) == report["archive_sha256"], "packet identity")
    require(
        report["files"]
        == {path: digest(contents) for path, contents in inputs.items()},
        "selected bytes",
    )
    for key, contents in inputs.items():
        # Public runner paths are retained byte for byte, never replaced with local paths.
        if b"/home/" in contents:
            require(
                key in ("precheck/drc_sg13cmos5l.xml", "submission/resolved.json")
                and b"/home/" not in contents.replace(b"/home/runner/", b""),
                "host identity",
            )
        require(
            not re.search(
                rb"/Users/|/private/var/|/var/folders/|github_pat_|ghp_[A-Za-z0-9]|sk-proj-|BEGIN PRIVATE KEY|TOKEN=[a-zA-Z0-9]",
                contents,
            ),
            "unexpected private bytes",
        )
    require(
        report["proof"]["next_bits"] == 142
        and report["proof"]["outputs"] == 24
        and report["proof"]["free_bits"] == 161
        and report["proof"]["tap_count"] == 16
        and len(report["proof"]["counterexamples"]) == 10
        and digest(formatted(report["registers"]))
        == report["proof"]["topology_sha256"],
        "proof coverage",
    )
    logical = wires.logical(inputs[d.NET], stage.split(mode)[1])
    return {
        "run": RUNS[mode],
        "archive": digest(blob),
        "receipt": digest(formatted(report)),
        "gds": report["gds_sha256"],
        "spef": report["spef_sha256"],
        "net": digest(inputs[d.NET]),
        "constraint": digest(inputs[d.SDC]),
        "boolean_names": digest(logical),
        "artifact_ids": {name: a["id"] for name, a in provenance["artifacts"].items()},
    }


def manifest(folder=d.BASE):
    rows = {}
    for mode in stage.MODES:
        dest = folder / mode
        report = (dest / "delivery.json").read_bytes()
        doc = json.loads(report)
        blob = (dest / "delivery.tar.xz").read_bytes()
        require(
            formatted(doc) == report
            and doc["physical"] is doc["approved"] is False
            and doc["decision"] == "HOLD",
            "noncanonical or mislabeled delivery",
        )
        rows[mode] = match(mode, doc, blob, d.recover(blob))
        sidecar = dest / "capture.json"
        if sidecar.exists():
            require(
                sidecar.read_bytes()
                == formatted(
                    {
                        "run_data": doc["run_data"],
                        "archive_sha256": digest(blob),
                        "evidence": "isolated_macro",
                        "physical": False,
                        "approved": False,
                        "decision": "HOLD",
                    }
                ),
                "capture receipt",
            )
    for field in ("run", "gds", "spef", "net", "archive", "receipt"):
        require(len({row[field] for row in rows.values()}) == 6, "duplicate " + field)
    require(
        len({v for row in rows.values() for v in row["artifact_ids"].values()}) == 24,
        "artifact overlap",
    )
    require(
        len({r["constraint"] for r in rows.values()}) == 1, "changed clock constraints"
    )
    return formatted(
        {
            "schema": "sv-f-runs-1",
            "freeze": d.FREEZE,
            "projects": d.PROJECTS,
            "job_revision": collect.SOURCE,
            "evidence": "isolated_macro",
            "decision": "HOLD",
            "approved": False,
            "physical": False,
            "rows": rows,
        }
    )


def verify(folder=d.BASE):
    result = manifest(folder)
    require(LOCK.read_bytes() == result, "archived data changed")
    print(
        "Verified six first runs, 24 artifact identities and 198 selected members.",
        digest(result),
        flush=True,
    )


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--folder", type=Path, default=d.BASE)
    args = cli.parse_args()
    if args.record:
        value = manifest(args.folder)
        with LOCK.open("xb") as fp:
            fp.write(value)
    verify(args.folder)
