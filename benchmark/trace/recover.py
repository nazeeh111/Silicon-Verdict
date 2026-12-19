"""Recheck the original failing netlists with named oracle ports and no re-layout."""

import argparse
import json
from pathlib import Path
from tempfile import mkdtemp

from manufacturing.records import REPOSITORY, digest, require, tree

from . import blocks, eda, inspect_run

BROKEN = "5f9e0d20aebafaf51d9dcb876456d8e03358ca9a"
EXPECTED = {
    "left": "8323d46893f4a4a47f05d7c44dea17fc445eb7220c78d1e0d40c628f9c00a42e",
    "right": "60b3f2e112790e49ed9e33f654f9b9589f2ced0a25e9db9870ddf6eb09cb155b",
}


def rerun(download=False):
    evidence = tree(BROKEN, download)
    receipt = json.loads(evidence["manifest.json"])
    require(
        receipt["html_url"] == REPOSITORY + "/actions/runs/50520855988"
        and receipt["conclusion"] == "failure",
        "check the failed build",
    )
    eda.OUT.mkdir(parents=True, exist_ok=True)
    work = Path(mkdtemp(prefix="checker-", dir=eda.OUT))
    print("Retaining proof logs at", work, flush=True)
    for side, expected in EXPECTED.items():
        key = f"audit/trace/records/addsub-68-ks-asic-{side}.json"
        require(digest(evidence[key]) == receipt["files"][key], "captured bundle")
        info, parts = inspect_run.unpack(evidence[key])
        old = parts[f"{side}/proof.log"]
        routed = parts[f"{side}/routed.v"]
        require(
            info["success"] is False
            and "Resizing cell port" in old
            and digest(routed.encode()) == expected,
            "original failure missing",
        )
        d = work / side
        d.mkdir()
        (d / "routed.v").write_text(routed)
        oracle = blocks.oracle(68, "addsub", True).replace(
            "module compare(", "module check("
        )
        (d / "oracle.v").write_text(oracle)
        eda.sv4.prove(d, "routed.v")
        inspect_run.controls((d / "proof.log").read_text())
        print("Checked", side, expected, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    rerun(args.fetch)
