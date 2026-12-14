"""Validate the frozen software rehearsal, optionally from the public evidence tree."""

import argparse
from pathlib import Path

from manufacturing.records import REPOSITORY, digest, require, tree
from .campaign import traceable
from .reader import FOLDER, read
from .demo import CONTROL

REPORTS = FOLDER / "implementation"
DATA = REPORTS / "fixture"
LOCK = "7b00d26551fd4702946394e7f85d57448003245b2fc41079afc7211b19dbd6eb"
EVIDENCE = "4940db21d17afd59eac19caa3783b8e6fd7004b7"
CHIPS = ("paired-calibration", "practice-ihp")
EXAMPLE = (
    "example-hashes.json",
    "result.json",
    "sealed/model.json",
    "sealed/prediction.json",
)


def verify(example=None, *, raw=False, fetch=False):
    record = REPORTS / "transfer-receipt.json"
    require(digest(record.read_bytes()) == LOCK, "changed evidence inventory")
    manifest = read(record)
    members = {"audit/lineage-demo/" + k: DATA / "lineage-demo" / k for k in EXAMPLE}
    members.update(
        {
            "audit/" + k + "/build/verify/verification.json": DATA / (k + ".json")
            for k in CHIPS
        }
    )
    require(
        manifest["path"] == ".github/workflows/lineage.yml"
        and manifest["conclusion"] == "success"
        and manifest["html_url"] == REPOSITORY + "/actions/runs/49251429825"
        and manifest["files"]
        == {k: digest(path.read_bytes()) for k, path in members.items()},
        "different rehearsal",
    )
    if raw or fetch:
        saved = tree(EVIDENCE, fetch)
        require(
            saved["manifest.json"] == record.read_bytes()
            and all(saved[k] == p.read_bytes() for k, p in members.items()),
            "different evidence tree",
        )
    for name, vehicle in zip(CHIPS, CONTROL, strict=True):
        report = read(DATA / (name + ".json"))
        require(
            report["rtl_sha256"] == read(vehicle)["checks"]["src/project.v"]
            and report["rtl"] == "PASS trials=65556 checks=3605580"
            and report["generic_gates"] == "PASS trials=276 checks=15180"
            and report["negative"] == "edge-count mutation rejected"
            and report["formal"]
            == "PASS 10 symbolic steps, 8 enabled clocks after reset, final read",
            "partial logic test",
        )
    base = DATA / "lineage-demo"
    m = read(base / "sealed/model.json")
    p = read(base / "sealed/prediction.json")
    scores = read(base / "result.json")
    pins = read(base / "example-hashes.json")
    require(
        m["reader"] == traceable()
        and scores["evidence"] == p["evidence"] == m["evidence"] == "fixture"
        and pins["frozen"]
        == digest((base / "sealed/prediction.json").read_bytes())
        == scores["published_sha256"]
        and p["model_sha256"]
        == scores["model_sha256"]
        == digest((base / "sealed/model.json").read_bytes())
        and p["target_layout_record_sha256"] == m["target_sha256"] == pins["target"]
        and p["transfer"]["training"] == m["calibration_sha256"] == pins["calibration"]
        and m["fit"]["included_by_die"]
        == {"earlier-1": 12, "earlier-2": 12, "earlier-3": 6}
        and [row["complete_cases"] for row in scores["tasks"]] == [2, 3]
        and [m["absent"], scores["absent"]] == [["earlier-4"], ["future-4"]]
        and scores["publishable_without_review"]
        is scores["authorizes_testing"]
        is False,
        "wrong fixture identities",
    )
    if example:
        require(
            all((base / n).read_bytes() == (example / n).read_bytes() for n in EXAMPLE),
            "different host result",
        )
    print(
        "Two practice RTL checks, 30 fixture intervals, 2 + 3 fixture decisions. Zero measurements."
    )
    print("Software forecast", pins["frozen"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--example", type=Path, help="compare a regenerated CLI example")
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    verify(args.example, raw=args.raw, fetch=args.fetch)
