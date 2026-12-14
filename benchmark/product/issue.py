"""Bind the methods, designs, horizons and analysis code before evaluation."""

import argparse
import json

from . import sources as s
from .sources import DATA, HERE, ROOT, dump, need, put, sha

SOURCE = DATA / "source.json"
BEFORE = DATA / "before.json"
INPUTS = [
    HERE / name
    for name in (
        "plan.md",
        "inputs.json",
        "sources.py",
        "issue.py",
        "io.py",
        "truth.py",
        "logic.py",
        "asic.py",
        "fixture.py",
        "rank.py",
        "timing.py",
        "route.tcl",
        "run.sh",
        "test_truth.py",
        "test_ranking.py",
        "acquire.py",
    )
] + [
    ROOT / path
    for path in (
        "benchmark/unmapped/primitives.py",
        "benchmark/portability/flow.py",
        "benchmark/portability/read.tcl",
        "benchmark/portability/design.sdc",
        "benchmark/portability/reader.py",
        "benchmark/mirror/net_check.py",
        "benchmark/mirror/interconnect.py",
        "scripts/ci-toolchain.sh",
        "characterization/cmos5l.json",
        "characterization/library.py",
    )
]


def identity():
    return {f.relative_to(ROOT).as_posix(): sha(f.read_bytes()) for f in INPUTS}


def arrange(forms):
    return {
        "schema": "sv-products-source-1",
        "physical": False,
        "approved": False,
        "operators_share_source": True,
        "groups": {k: list(v) for k, v in s.GROUPS.items()},
        "source": {label: sha(src.encode()) for label, src in forms.items()},
        "files": identity(),
    }


def check(forms=None):
    record = json.loads(SOURCE.read_bytes())
    need(
        record["files"] == identity()
        and record["physical"] is record["approved"] is False
        and list(record["source"]) == list(s.LABELS),
        "source agreement",
    )
    if forms is not None:
        need(arrange(forms) == record, "panel code or label changed")
    return record


def verified(cache=s.STORE, fetch=False):
    inputs = s.table(cache, fetch)
    check(inputs)
    return inputs


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=s.Path, default=s.STORE)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--issue", action="store_true")
    args = p.parse_args()
    data = s.table(args.cache, args.fetch)
    if args.issue:
        put(SOURCE, dump(arrange(data)))
    report = check(data)
    print(
        len(report["source"]),
        "labels",
        len(report["files"]),
        "implementation files",
        sha(SOURCE.read_bytes()),
    )
