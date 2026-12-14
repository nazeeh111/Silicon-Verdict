"""Audit a second four-tile build without moving any selection or changing a view."""

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

from manufacturing import contest
from manufacturing import records as m
from manufacturing.density.place import insert
from manufacturing.records import TOP, digest, formatted, from_zip, require, tree

from . import check, extract, sources, stage

REV = "0b6f2d0121bf9567e06a139b0379a1410476a9ee"
RUN = "49406581952"
RULE = "6741492133aff09cc9411016503cf6542e598ab9f6cd59cf00c9db3741bd97cc"
FLOW = "aa27187590687b6135450f4b0653ba2aa9e1b5335ba68a4a97bf25238b55dd65"
RESULT = "7b5146523113549ab5f9adc2acc8511759a9d68fdf9fcdc616c6f2df5ae3d14d"
OUTPUT = check.DEST / "rebuild.json"
FILES = (
    sources.BUILD,
    "bench/lineage/monitor.py",
    "bench/lineage/outline/stage.py",
    "bench/lineage/outline/probes.json",
    *("bench/" + v for v in ("model.py", "rtl.py")),
    "test/Makefile",
    "test/protocol.v",
    "test/verify.py",
    "firmware/sv_board.py",
    "LICENSE",
    "src/project.v",
    "src/config.json",
    "info.yaml",
    "test/tb.sv",
    "test/xunit.py",
    "docs/info.md",
)


def origins():
    require(
        digest((stage.ROOT / "rebuild.md").read_bytes()) == RULE,
        "wrong replication plan",
    )
    tables = []
    for revision in (sources.REV, REV):
        table = {}
        for key in FILES:
            data = subprocess.check_output(
                ["git", "--no-replace-objects", "show", revision + ":" + key],
                cwd=sources.ROOT,
            )
            table[key] = digest(data)
        require(
            table[sources.BUILD] == FLOW and table[FILES[3]] == stage.LOCK,
            "different flow",
        )
        tables.append(table)
    require(tables[0] == tables[1], "input files diverged")
    return tables[0]


def receipt(sha, kit, run, revision, fetch=False):
    require(re.fullmatch("[0-9a-f]{40}", sha), "exact revision only")
    base = tree(sha, fetch)
    raw = base.pop("manifest.json")
    require(base.pop("README.md"), "no provenance")
    d = json.loads(raw)
    require(
        d["conclusion"] == "success"
        and d["head_sha"] == revision
        and d["path"] == sources.BUILD
        and d["run_attempt"] == 1
        and d["html_url"] == m.REPOSITORY + "/actions/runs/" + run
        and d["files"] == {name: digest(body) for name, body in base.items()}
        and sum(z["selected"] for z in d["artifacts"])
        == len(base)
        == (1 if kit else 96),
        "different build roster",
    )
    if kit:
        require(
            set(base) == {"tt_submission.zip"} and len(d["artifacts"]) == 1,
            "kit inventory",
        )
    return d, base, digest(raw)


def builds(first, second, material, fetch=False):
    results = []
    for episode, p in enumerate((first, second)):
        rev, run = (sources.REV, sources.RUNS["2x2"]) if episode == 0 else (REV, RUN)
        info, files, checksum = receipt(p["evidence"], False, run, rev, fetch)
        kit, archive, identity = receipt(p["kit_tree"], True, run, rev, fetch)
        pin = {**p, "run": run, "revision": rev, "manifest_sha256": checksum}
        require(all(pin[k] == v for k, v in p.items()), "altered receipt fields")
        sub = [a for a in info["artifacts"] if a["name"] == "tt_submission"]
        require(
            len(sub) == 1
            and all(
                sub[0][k] == kit["artifacts"][0][k]
                for k in ("name", "id", "size_in_bytes", "digest")
            ),
            "kit origin",
        )
        layout, _, raw = contest.inspect_vehicle(
            pin,
            material,
            digest(formatted(material)),
            sources.BUILD,
            False,
            johnson=True,
            tiles="2x2",
        )
        require(raw == archive["tt_submission.zip"], "changed package")
        sources.extent(files, "2x2")
        results.append(
            (
                info,
                files,
                from_zip(raw),
                {**pin, "kit_manifest": identity, "geometry": layout},
            )
        )
    return results


def classify(a, b, normalize=False):
    out = {}
    for name in sorted(a.keys() | b.keys()):
        if name not in a or name not in b:
            grade = "added" if name in b else "removed"
        elif a[name] == b[name]:
            grade = "exact"
        elif normalize and m.norm(name, a[name]) == m.norm(name, b[name]):
            grade = "metadata"
        else:
            grade = "changed"
        out[name] = {
            "first": digest(a[name]) if name in a else None,
            "repeat": digest(b[name]) if name in b else None,
            "match": grade,
        }
    return out


def metal(left, right):
    norm = m.normalize_gds
    if norm(left) != norm(right):
        return {"applied": False, "reason": "different bare geometry"}
    data = check.DEST / "devices"
    report = check.document(data / "density.json", extract.DIAGNOSTIC)["diagnostic"]
    boxes = check.document(data / "rectangles.json", extract.BOXES)
    output = []
    checks = []
    for raw in (left, right):
        revised, item = insert(raw, boxes)
        offset = item["position"]
        stop = offset + item["length"]
        require(
            item == report["insert"] and revised[:offset] + revised[stop:] == raw,
            "different insertion",
        )
        checks.append(digest(revised))
        output.append(norm(revised))
    require(checks[0] == report["diagnostic"], "reference fill changed")
    return {
        "applied": True,
        "matches": output[0] == output[1],
        "raw": checks,
        "date_normalized": [digest(f[0]) for f in output],
        "insertion": report["insert"],
    }


def audit(sha, kit, fetch=False):
    raw = origins()
    first = check.document(check.DEST / "run.json", check.RUN)
    second = {"evidence": sha, "kit_tree": kit}
    items = stage.locked()["designs"]["2x2"]["checks"]
    sources.WORK.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(
        dir=sources.WORK, ignore_cleanup_errors=True
    ) as path:
        project = stage.stage(Path(path) / "chip", "2x2")
        stage.verify(project, "2x2")
    vehicle = {**stage.templates()[0], "checks": items}
    a, b = builds(first, second, vehicle, fetch)
    reports = classify(a[1], b[1], True)
    zips = classify(a[2], b[2])
    variants = [
        n for n, d in reports.items() if d["match"] not in ("exact", "metadata")
    ]
    detail = None
    if not variants:
        detail = m.compare([(a[0], a[1]), (b[0], b[1])], gate_count=16717)
    name = "submission/" + TOP + ".gds"
    proof = metal(a[1][name], b[1][name])
    return {
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "source_comparison": raw,
        "protocol": RULE,
        "project_checks": items,
        "first": a[3],
        "repeat": b[3],
        "files": reports,
        "workflow_archives": zips,
        "disagreements": variants,
        "engineering": detail,
        "in_memory_only": proof,
    }


def replay(raw=False, fetch=False):
    doc = check.document(OUTPUT, RESULT)
    p = doc["repeat"]
    files = doc["files"]
    require(
        doc["protocol"] == RULE == digest((stage.ROOT / "rebuild.md").read_bytes())
        and p["run"] == RUN
        and p["revision"] == REV
        and doc["decision"] == "HOLD"
        and doc["physical"] is doc["approved"] is False
        and doc["first"]["run"] == sources.RUNS["2x2"]
        and doc["project_checks"] == stage.locked()["designs"]["2x2"]["checks"]
        and doc["source_comparison"][sources.BUILD] == FLOW,
        "scope",
    )
    if raw or fetch:
        require(
            formatted(audit(p["evidence"], p["kit_tree"], fetch)) == formatted(doc),
            "fresh comparison differs",
        )
    return doc, len(files), sum(r["match"] == "exact" for r in files.values())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--issue", nargs=2, metavar=("REPORT", "KIT"))
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    if args.issue:
        buf = formatted(audit(*args.issue, args.fetch))
        with OUTPUT.open("xb") as f:
            f.write(buf)
        print(digest(buf))
    else:
        report, n, same = replay(args.raw, args.fetch)
        print(
            same,
            "of",
            n,
            "byte-identical. Other than metadata",
            report["disagreements"],
            "diagnostic match",
            report["in_memory_only"].get("matches"),
            "HOLD",
        )
