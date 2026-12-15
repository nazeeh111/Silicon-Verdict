"""Validate the frozen software rehearsal, optionally from the public evidence tree."""

import argparse
from pathlib import Path

from manufacturing.records import REPOSITORY, digest, require, tree

from .campaign import traceable
from .demo import CONTROL
from .reader import FOLDER, read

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
CHECKED = DATA / "exact-clock"
REPLAY = {
    "example-hashes.json": "41416e6d0cce5d3a411160cbcd7400d46272f537d885679ed88dcf60e95d2d89",
    "result.json": "4d2b250334236004c01dd4cb73e3cb9a36493f916cec0b8c045962f9bfd94ee9",
    "sealed/model.json": "de6a153ec3fba9365ca3301cf2d4cc6a1d153251925e1beec5a50195087fd950",
    "sealed/prediction.json": "7bc89bf2660eeb1dc66626a6bbfb8523681d1d1c061ea3879ef6b6af8e18c104",
}
PRIOR = DATA / "qualified"
PREVIOUS = {
    "example-hashes.json": "38f648e7666873eb53fb4817c323d6d74a905d25077e99bb3f4465cfe14870cc",
    "result.json": "916dd9fcb72dcb2a0d260bf5ee947e73871e676e473144ca1368fc89d88ab507",
    "sealed/model.json": "fd0ed8bd1e56d93a5390773f5de6f85767ccd905e3172ff2c76b844dfd6d54b5",
    "sealed/prediction.json": "2acc6fe38eea4d4a123af75b53f647b8ef12a1e207fb9d847bda78e1682cc5c2",
}


def original_reader():
    reader = traceable()
    saved = FOLDER.parents[1] / "benchmark/rehearsal/original"
    for name in ("trace.py", "model.py"):
        reader[name] = digest((saved / (name + ".txt")).read_bytes())
    return reader


def compare_revision(base, root, hashes, reader):
    """Preserve the original public record and verify the current reader separately."""
    require(
        set(hashes) == set(EXAMPLE)
        and all(digest((root / k).read_bytes()) == v for k, v in hashes.items()),
        "updated fixture identity",
    )
    new = {n: read(root / n) for n in EXAMPLE}
    old = {n: read(base / n) for n in EXAMPLE}
    records = new["result.json"]
    forecast = new["sealed/prediction.json"]
    require(
        new["sealed/model.json"]["reader"] == reader
        and records["published_sha256"]
        == new["example-hashes.json"]["frozen"]
        == hashes["sealed/prediction.json"]
        and records["model_sha256"]
        == forecast["model_sha256"]
        == hashes["sealed/model.json"],
        "different model or prediction",
    )
    for records in (old, new):
        del records["sealed/model.json"]["reader"]
        del records["sealed/prediction.json"]["model_sha256"]
        del records["example-hashes.json"]["frozen"]
        for field in ("model_sha256", "published_sha256"):
            del records["result.json"][field]
        for row in records["result.json"]["records"]:
            # The raw header and setup commit to the changed prediction.
            del row["raw"]
            del row["setup"]
    require(old == new, "fixture decisions or uncertainty changed")


def check_revision(base):
    """Only the timestamp arithmetic changed after the second rehearsal."""
    prior = traceable()
    prior["trace.py"] = digest((PRIOR / "earlier-trace.py.txt").read_bytes())
    compare_revision(base, PRIOR, PREVIOUS, prior)
    compare_revision(PRIOR, CHECKED, REPLAY, traceable())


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
        m["reader"] == original_reader()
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
    check_revision(base)
    if example:
        require(
            all(
                (CHECKED / n).read_bytes() == (example / n).read_bytes()
                for n in EXAMPLE
            ),
            "different host result",
        )
    print(
        "Two practice RTL checks, 30 fixture intervals, 2 + 3 fixture decisions. Zero measurements."
    )
    print("Original software forecast", pins["frozen"])
    print("Stricter waveform reader", PREVIOUS["sealed/prediction.json"])
    print("Decimal timestamps", REPLAY["sealed/prediction.json"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--example", type=Path, help="compare a regenerated CLI example")
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    verify(args.example, raw=args.raw, fetch=args.fetch)
