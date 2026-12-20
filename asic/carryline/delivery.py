"""Join the two fallback layouts to the exact, pre-registered project exports."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from asic.deployment.delivery import provenance
from characterization.paired.search import SDF
from manufacturing.records import check, formatted, from_zip, tree

from . import stage
from .proof import Network
from .stage import HERE, TOP, digest, require

SOURCE = "bf278b5e82dc9323aceac15fa14bde0a17d9d748"
LOCK = "9eb895d80e9e0e808762cff6aec2246ddbbcfdf670c82f9aebd3e19ab52f6516"
RUNS = {"carrysquare": "50565962782", "carryflipsquare": "50565988812"}
FAILURES = {
    "carryline": (
        "50565593735",
        156025717789,
        "10340658c39640b41c7b1e2dd7d6e17424699ae2d0252cbc7381b620fb9c9186",
    ),
    "carryflip": (
        "50565643269",
        156025880420,
        "6aaf36280ad5e29ec0a19d1bc7b7c802c1db6d8e7ccce2b2e0819b17dae6ff51",
    ),
}
RECORDS = HERE / "records"


def fallback():
    """Keep the first trials in the analysis, including the placement failures."""
    raw = (HERE / "area.json").read_bytes()
    require(
        digest(raw)
        == "0c3d1b80790cbbc64c3b1c9dc510e82a8ddfcc36d598db5018fa9db7cb05fb17",
        "changed area screen",
    )
    screen = json.loads(raw)
    require(
        screen["first_pair"] == "1x2"
        and max(m["area_um2"] for m in screen["layouts"].values())
        <= screen["ceiling_um2"],
        "screen did not select the small pair",
    )
    for mode, (run, job, archive) in FAILURES.items():
        data = json.loads((RECORDS / (mode + "-failed.json")).read_bytes())
        meta = data["run"]
        require(
            data["schema"] == "sv-carryline-failure-1"
            and data["mode"] == mode
            and data["job"] == job
            and data["physical"] is data["approved"] is False
            and meta["head_sha"] == SOURCE
            and meta["run_attempt"] == 1
            and meta["conclusion"] == "failure"
            and meta["html_url"]
            == "https://github.com/nazeeh111/Silicon-Verdict/actions/runs/" + run
            and [a["digest"] for a in data["artifacts"] if a["name"] == "GDS_logs"]
            == ["sha256:" + archive]
            and any(
                "37-openroad-resizertimingpostcts [ERROR DPL-0038] Utilization greater than 100%"
                in a["message"]
                for a in data["annotations"]
            ),
            "unverified first attempt",
        )


def anchor(mode, run):
    def published(kind):
        return subprocess.check_output(
            ["git", "rev-parse", "--verify", f"origin/codex/{kind}-{run}"],
            cwd=stage.ROOT,
            text=True,
        ).strip()

    facts = published("evidence")
    return {
        "evidence": facts,
        "kit_tree": published("kit"),
        "revision": SOURCE,
        "run": run,
        "manifest_sha256": digest(tree(facts)["manifest.json"]),
        "mode": mode,
    }


def verify_pin(mode, pin):
    require(
        mode in RUNS
        and pin["mode"] == mode
        and pin["revision"] == SOURCE
        and pin["run"] == RUNS[mode]
        and all(re.fullmatch("[0-9a-f]{40}", pin[k]) for k in ("evidence", "kit_tree"))
        and pin["kit_tree"] != pin["evidence"]
        and re.fullmatch("[0-9a-f]{64}", pin["manifest_sha256"]),
        "different build identity",
    )


def fanout(mode, files, net):
    """Keep the full electrical exception as a HOLD in every view."""
    defect = mode == "carryflipsquare"
    found = {}
    for corner, (label, _) in SDF.items():
        report = files[
            f"reports/55-openroad-stapostpnr/nom_{label}/checks.rpt"
        ].decode()
        block = (
            report.split("max fanout\n", 1)[1].split("===", 1)[0]
            if "max fanout\n" in report
            else ""
        )
        invalid = [" ".join(t.split()) for t in block.splitlines() if "(VIOLATED)" in t]
        require(
            invalid == (["fanout301/X 8 9 (VIOLATED)"] if defect else []),
            "different fanout report",
        )
        found[corner] = invalid
    if not defect:
        return {"violations": 0, "reports": found}
    graph = Network(net.decode())
    kind, pin, ports = graph.cells["fanout301"]
    require(
        (kind, pin, ports)
        == ("sg13cmos5l_buf_1", "X", {"A": "lane_0.a[14]", "X": "net301"})
        and graph.registers[graph.drivers[ports["A"]]][0] == 270,
        "unknown overloaded buffer",
    )
    sinks = sorted(
        f"{node}/{p}"
        for node, (_, output, pins) in graph.cells.items()
        for p, w in pins.items()
        if p != output and w == ports["X"]
    )
    require(
        len(sinks) == 8
        and re.findall(rb"sg13cmos5l_antennanp\s+(\w+)\s*\(\s*\.A\(net301\)\s*\);", net)
        == [b"ANTENNA_7"],
        "changed fanout loads",
    )
    return {
        "violations": 1,
        "reports": found,
        "pin": "fanout301/X",
        "net": "net301",
        "root": "operand[14]",
        "logic": sinks,
        "diode": "ANTENNA_7/A",
        "limit": 8,
        "actual": 9,
    }


def inspect(mode, pin, fetch=False):
    verify_pin(mode, pin)
    fallback()
    require(
        stage.LOCK.read_bytes() == stage.manifest()
        and digest(stage.LOCK.read_bytes()) == LOCK,
        "different study registration",
    )
    meta, files, archive = provenance(
        pin, tree(pin["evidence"], fetch), tree(pin["kit_tree"], fetch)
    )
    project = stage.files(mode)
    original = from_zip(archive)
    for key in [
        "src/project.v",
        "src/config.json",
        "info.yaml",
        "LICENSE",
        "docs/info.md",
    ]:
        require(original[key] == project[key].encode(), "changed input " + key)
    for key, data in files.items():
        if key.startswith("submission/"):
            require(original["tt_" + key] == data, "changed output " + key)
    require(
        stage.SIGNATURE.encode() in files["gatelevel/results.xml"],
        "different gate test",
    )
    fault = fanout(mode, files, files["submission/" + TOP + ".v"])
    passed = check(
        meta,
        files,
        gate_count=stage.CASES * 77,
        expected_fanout_faults=fault["violations"],
        gate_trials=stage.CASES,
    )
    area = 419.52 * 313.74
    require(abs(passed["area_um2"] - area) < 0.5, "die outline")
    net = files["submission/" + TOP + ".v"]
    spef = files["submission/" + TOP + ".nom.spef"]
    sdc = files["final/sdc/" + TOP + ".sdc"]
    require(
        b"-period 125.0000" in sdc
        and b"set_clock_uncertainty 0.2500" in sdc
        and sdc.count(b"create_clock ") == 1,
        "wrong clock contract",
    )
    sdf = {
        k: files[f"final/sdf/nom_{corner}/{TOP}__nom_{corner}.sdf"]
        for k, (corner, _) in SDF.items()
    }
    metrics = json.loads(files["final/metrics.json"])
    report = {
        **passed,
        "schema": "sv-carryline-delivery-1",
        "pin": pin,
        "tiles": stage.shape(mode),
        "qualified_for_hardware": False,
        "approved_for_submission": False,
        "physical": False,
        "decision": "HOLD",
        "fanout": fault,
        "electrical_exception": bool(fault["violations"]),
        "plan": stage.PLAN,
        "projects": LOCK,
        "net_sha256": digest(net),
        "sdc_sha256": digest(sdc),
        "kit_sha256": digest(archive),
        "sdf_sha256": {k: digest(v) for k, v in sdf.items()},
        "registers": Network(net.decode()).structure(),
        "logic_cells": metrics["design__instance__count__stdcell"],
        "cell_utilization": metrics["design__instance__utilization__stdcell"],
        "methods": [stage.PROGRAMS[i] for i in stage.methods(mode)],
        "gate_result": stage.SIGNATURE,
    }
    return report, net, sdc, spef, sdf


def read(mode, fetch=False):
    body = (RECORDS / (mode + ".json")).read_bytes()
    batch = inspect(mode, json.loads(body)["pin"], fetch)
    require(formatted(batch[0]) == body, "changed archived result")
    return batch


def bind():
    require(not any((RECORDS / (k + ".json")).exists() for k in RUNS), "record exists")
    outputs = {}
    for mode, run in RUNS.items():
        doc, *_ = inspect(mode, anchor(mode, run))
        print(mode, doc["gds_sha256"], doc["registers"]["repair_delays"], flush=True)
        outputs[mode] = formatted(doc)
    RECORDS.mkdir(exist_ok=True)
    for key, body in outputs.items():
        with (RECORDS / (key + ".json")).open("xb") as file:
            file.write(body)


def extract(mode, folder, fetch=False):
    info = json.loads((RECORDS / (mode + ".json")).read_bytes())
    verify_pin(mode, info["pin"])
    project = stage.files(mode)
    require(digest(stage.manifest()) == LOCK, "changed sources")
    blob = tree(info["pin"]["kit_tree"], fetch)["tt_submission.zip"]
    require(digest(blob) == info["kit_sha256"], "archive identity")
    folder.mkdir(exist_ok=False, parents=True)
    with (folder / "tt_submission.zip").open("xb") as out:
        out.write(blob)
    for name, value in project.items():
        path = folder / "project" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(value.encode())
    (folder / "TRACE-LICENSE").write_bytes(
        (stage.UPSTREAM / "upstream/LICENSE").read_bytes()
    )
    (folder / "review.json").write_bytes(formatted(info))
    print("HOLD", mode, "review material only", digest(blob))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--bind", action="store_true", help=argparse.SUPPRESS)
    action.add_argument(
        "--extract", type=Path, help="restore all inspection inputs in a new folder"
    )
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    if args.bind:
        bind()
    if args.extract:
        require(not args.extract.exists(), "directory exists")
    for name in RUNS:
        read(name, args.fetch)
        if args.extract:
            extract(name, args.extract / name)
    print(
        "Verified two placement failures, two fallback builds, netlists and physical design records. HOLD."
    )
