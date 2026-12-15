"""Check the Linux board archive and bind the two separate macOS synthesis results."""

import argparse
import json
from pathlib import Path

import paired

from asic.recurrence import archives
from firmware import mixed
from manufacturing.records import digest, formatted, require

ROOT = Path("fpga/paired-evidence")
REMOTE = "linux-x64"
LOCAL = "darwin-arm64"
LINUX = "b8a7abb6788cabe595800cd441dd49b09f3b9c45c2938a5cc11e6dc8d984598c"
ARTIFACTS = (paired.IMAGE, "icetime.rpt", "route.json", "rtl-simulate.log")
ANCHORS = {
    "mixed": "22b024e0496f31a17d27a24fb1ddacab63ba703a749338aaff463707f99bebdd",
    "swapped": "4c1fa2734e0ded36dc05c1c1bc753bab7aeeb81bb6f3b84d0537dfc088944a68",
}
LOCK = "ab6956a80ce1ed4e98ec4bd00415394d082340b2ceded960292bc88298d41508"


def capture(mode):
    src = paired.OUT / mode
    dst = ROOT / LOCAL / mode
    require(
        paired.flow.digest(src / "repacked.bin")
        == paired.flow.digest(src / paired.IMAGE)
        == ANCHORS[mode]
        and (src / "design.v").read_bytes() == paired.graph(mode)
        and (src / "tb.sv").read_bytes() == paired.bench(),
        "different source",
    )
    paired.flow.BUILD = src
    sync = paired.flow.synchronizers()
    log = (src / "rtl-simulate.log").read_text()
    require(paired.transcript(mode, log, True) == mixed.frames(mode), "source behavior")
    versions = {
        name: (src / ("version-" + name + ".log")).read_text().splitlines()[0]
        for name in ("yosys", "iverilog", "vvp", "nextpnr-ice40")
    }
    doc = {
        "evidence": "fpga_implementation",
        "physical": False,
        "approved": False,
        "layout": mode,
        "rtl": digest(paired.graph(mode)),
        "bench": digest(paired.bench()),
        "estimates": paired.flow.estimates(src),
        "synchronizers": sync,
        "tools": versions,
        "files": {f: paired.flow.digest(src / f) for f in ARTIFACTS},
    }
    dst.mkdir(exist_ok=False, parents=True)
    for item in ARTIFACTS:
        (dst / item).write_bytes((src / item).read_bytes())
    return doc


def verify(raw=False, fetch=False):
    local = ROOT / LOCAL / "inputs.json"
    require(paired.flow.digest(local) == LOCK, "local assignment digest")
    data = json.loads(local.read_bytes())
    base = ROOT / REMOTE
    proof = base / "paired-board.json"
    require(paired.flow.digest(proof) == LINUX, "Linux proof")
    document = json.loads(proof.read_bytes())
    manifest = archives.check(document, "paired-board")
    require(set(data) == set(mixed.ASSIGNMENTS), "assignment set")
    hashes = {}
    for mode in mixed.ASSIGNMENTS:
        source = base / mode
        mac = ROOT / LOCAL / mode
        result = paired.verify(mode, source)
        stub = data[mode]
        require(
            stub["evidence"] == "fpga_implementation"
            and stub["approved"] is stub["physical"] is False
            and stub["layout"] == result["mode"] == mode
            and stub["rtl"] == result["rtl"]
            and stub["bench"] == result["bench"]
            and stub["files"] == {f: paired.flow.digest(mac / f) for f in ARTIFACTS}
            and stub["files"][paired.IMAGE] == ANCHORS[mode]
            and stub["estimates"] == paired.flow.estimates(mac)
            and paired.transcript(mode, (mac / "rtl-simulate.log").read_text(), True)
            == mixed.frames(mode),
            "macOS image or timing",
        )
        print(mode, "macOS", stub["files"][paired.IMAGE], stub["estimates"])
        for name in [*paired.FILES, "summary.json"]:
            hashes[f"audit/fpga-mixed/{mode}/{name}"] = paired.flow.digest(
                source / name
            )
    require(hashes == manifest["files"], "Linux inventory")
    if raw or fetch:
        archives.raw(document, "paired-board", fetch)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for v in ("issue", "raw", "fetch"):
        cli.add_argument("--" + v, action="store_true")
    a = cli.parse_args()
    if a.issue:
        require(LOCK is None, "sealed")
        records = {k: capture(k) for k in mixed.ASSIGNMENTS}
        payload = formatted(records)
        with (ROOT / LOCAL / "inputs.json").open("xb") as f:
            f.write(payload)
        print("LOCK", digest(payload))
    else:
        verify(a.raw or a.fetch, a.fetch)
