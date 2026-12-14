"""Retain the actual Liberty miter, recipe and solver response for every cone."""

import argparse
import gzip
import json
import re
from pathlib import Path

from benchmark.product.sources import dump, need, put, sha

from . import coverage, solver

PINS = {
    "placed": "6296e3012932c4c2c769a569b7004b72d8a661d2c62c268afdf27e2e432c2792",
    "mapped": "15ef652859fb504d873883c3d60d9faad382c6d4dfb98858f89e6efad1e08dd2",
}
NAMES = ("pair.v", "check.ys", "query.log")


def verify(stage, folder=None):
    payload = gzip.decompress(
        (coverage.OUTPUT / (stage + "-paths.json.gz")).read_bytes()
    )
    need(sha(payload) == coverage.PINS[stage], "different path dataset")
    counts = json.loads(payload)
    coverage.decode(counts)
    stored = coverage.OUTPUT / (stage + "-solver.json.gz")
    cases = {
        p["label"] + "/" + p["orientation"]: p["certificate"] for p in counts["proofs"]
    }
    if folder:
        reports = {
            case: {n: (folder / case / n).read_text() for n in NAMES} for case in cases
        }
        body = dump(reports)
        need(not re.search(rb"/(Users|private|Volumes|home)/", body), "unsafe path")
        put(stored, gzip.compress(body, mtime=0))
    raw = gzip.decompress(stored.read_bytes())
    need(
        sha(raw) == PINS.get(stage) or (stage not in PINS and folder is not None),
        "different transcripts",
    )
    data = json.loads(raw)
    need(data.keys() == cases.keys(), "solver inventory")
    for name, cert in cases.items():
        files = data[name]
        v, s, t = [files[k] for k in NAMES]
        need(
            len(files) == 3
            and sha(v.encode()) == cert["miter"]
            and s.splitlines()[1:]
            == [
                "read_verilog -sv pair.v",
                "prep -flatten -top validate",
                "check -assert",
                "sat -verify -prove bad 0 -show-inputs",
                "sat -falsify -prove corrupt 0 -show-inputs",
            ]
            and s.splitlines()[0].endswith(
                "/.work/cmos/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"
            )
            and [l.strip() for l in t.splitlines() if "SAT proof finished" in l]
            == solver.EXPECTED
            and sorted(re.findall(r"(?m)^\s*\\([uv])\s+(\d+)\s+\w+\s+[01]{16}\s*$", t))
            == [("u", "1"), ("v", "2")],
            "solver evidence " + name,
        )
    print("PROOF", stage, sha(raw), len(cases), "netlists")
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("mapped", "placed"))
    p.add_argument("--retain", type=Path)
    a = p.parse_args()
    verify(a.stage, a.retain)
