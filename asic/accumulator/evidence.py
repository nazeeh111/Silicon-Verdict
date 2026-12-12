"""Check the actual one-tile workflow archives and repeated builds."""

import argparse
import json
import re

from manufacturing.records import (
    check,
    compare,
    digest,
    formatted,
    from_zip,
    REPOSITORY,
    require,
    tree,
)
from .stage import BASE, OUT, TOP
from .policies import STRATEGY, project

INPUT = BASE / "input"
PLAN = BASE / "plan.md"


def inputs(key, fetch=False):
    first = key.removesuffix("-repeat") == "first"
    mode = "area" if first else key.removesuffix("-repeat")
    require(mode in STRATEGY, "unknown strategy")
    pin = json.loads((INPUT / (key + ".json")).read_bytes())
    require(
        all(
            re.fullmatch("[0-9a-f]{40}", pin[t])
            for t in ("evidence", "kit_tree", "revision")
        ),
        "identity",
    )
    root = tree(pin["evidence"], fetch)
    require(
        digest(root["manifest.json"]) == pin["manifest_sha256"],
        "different evidence identifier",
    )
    manifest = json.loads(root["manifest.json"])
    require(
        manifest["conclusion"] == "success"
        and manifest["head_sha"] == pin["revision"]
        and manifest["path"] == ".github/workflows/accumulator.yaml"
        and manifest["html_url"] == REPOSITORY + "/actions/runs/" + pin["run"],
        "wrong workflow or design",
    )
    require(
        set(root) == set(manifest["files"]) | {"manifest.json", "README.md"},
        "evidence inventory",
    )
    for path, h in manifest["files"].items():
        require(digest(root[path]) == h, "altered file " + path)
    kit = tree(pin["kit_tree"], fetch)["tt_submission.zip"]
    (item,) = [x for x in manifest["artifacts"] if x["name"] == "tt_submission"]
    require(
        item["digest"] == "sha256:" + digest(kit) and item["size_in_bytes"] == len(kit),
        "kit identity",
    )
    members = from_zip(kit)
    source = project(mode, first=first)
    for name in (
        "src/project.v",
        "info.yaml",
        "src/config.json",
        "docs/info.md",
        "LICENSE",
    ):
        require(
            source[name].encode() == members[name], "different staged bytes " + name
        )
    for name in manifest["files"]:
        if name.startswith("submission/"):
            require(
                members["tt_" + name] == root[name], "changed archive member " + name
            )
    require(
        b"PASS trials=260 checks=8320 guards=37" in root["gatelevel/results.xml"],
        "gate test incomplete",
    )
    return pin, manifest, {n: root[n] for n in manifest["files"]}, kit


def record(key, fetch=False):
    p, m, files, kit = inputs(key, fetch)
    first = key.removesuffix("-repeat") == "first"
    summary = check(
        m, files, gate_count=8320, gate_trials=260, expected_fanout_faults=int(first)
    )
    summary["electrically_eligible"] = not first
    if first:
        rows = [
            row.strip()
            for k, v in files.items()
            if "stapostpnr" in k and k.endswith("/checks.rpt")
            for row in v.decode().splitlines()
            if "clkbuf_0_clk/X" in row and "VIOLATED" in row
        ]
        require(
            len(rows) == 3
            and all(
                x.split() == ["clkbuf_0_clk/X", "8", "16", "-8", "(VIOLATED)"]
                for x in rows
            ),
            "unrecognized exclusion",
        )
        summary["exclusion"] = {"observed": rows, "classification": "clock_fanout"}
    require(abs(summary["area_um2"] - 202.08 * 154.98) < 0.5, "wrong outline")
    mode = "area" if first else key.removesuffix("-repeat")
    prefix = "submission/" + TOP
    net = files[prefix + ".v"]
    spef = files[prefix + ".nom.spef"]
    sdc = files["final/sdc/" + TOP + ".sdc"]
    require(
        b"-period 20.0000" in sdc
        and b"set_clock_uncertainty 0.2500" in sdc
        and b"set_input_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {ui_in[0]}]"
        in sdc,
        "wrong input or clock assumptions",
    )
    from characterization.paired.search import SDF

    sdfs = {
        c: files[f"final/sdf/nom_{n}/{TOP}__nom_{n}.sdf"] for c, (n, _) in SDF.items()
    }
    metrics = json.loads(files["final/metrics.json"])
    summary.update(
        tiles="1x1",
        evidence="asic_implementation",
        physical=False,
        approved_for_submission=False,
        kit_sha256=digest(kit),
        stage=key,
        plan=digest(PLAN.read_bytes()),
        netlist=digest(net),
        mapping=STRATEGY[mode],
        run_receipt=p,
        gate_trials=260,
        checks=8320,
        guard_checks=37,
        rtl_sha256=digest(project(mode)["src/project.v"].encode()),
        sdc_sha256=digest(sdc),
        sdf_sha256={c: digest(b) for c, b in sdfs.items()},
        logic_cells=metrics["design__instance__count__stdcell"],
        utilization=metrics["design__instance__utilization__stdcell"],
    )
    return summary, net, sdc, spef, sdfs


def repeated(mode, fetch=False):
    both = []
    for key in (mode, mode + "-repeat"):
        _, m, files, _ = inputs(key, fetch)
        both.append((m, files))
    require(both[0][0]["html_url"] != both[1][0]["html_url"], "repeated identifier")
    return compare(both, gate_count=8320, gate_trials=260)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=[*STRATEGY, "first"])
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--compare", action="store_true")
    p.add_argument("--extract", action="store_true")
    a = p.parse_args()
    data, chip, *_ = record(a.mode, a.fetch)
    if a.extract:
        dest = OUT / a.mode
        dest.mkdir(exist_ok=True, parents=True)
        (dest / "route.v").write_bytes(chip)
    if a.compare:
        data = repeated(a.mode, a.fetch)
    print(formatted(data).decode(), end="")
