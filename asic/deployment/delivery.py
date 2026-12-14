"""Recover one engineering build by its content hashes and verify the matched exchange."""

import argparse
import json
import re
import subprocess

from characterization.paired.search import SDF
from manufacturing.records import (
    REPOSITORY,
    check,
    compare,
    digest,
    formatted,
    from_zip,
    require,
    tree,
)

from . import forecast, stage
from . import panel as p

ROOT = p.RECORDS / "launch"
TOP = stage.TOP
DEVICES = p.BASE / "silicon-checks"


def lookup(key):
    mode = key.removesuffix("-repeat")
    require(mode in p.SIDES, "unknown assignment")
    file = ROOT / (key + ".json")
    pin = json.loads(file.read_bytes())
    require(
        all(
            re.fullmatch("[0-9a-f]{40}", pin[k])
            for k in ("revision", "kit_tree", "evidence")
        )
        and re.fullmatch("[0-9a-f]{64}", pin["manifest_sha256"])
        and re.fullmatch("[1-9][0-9]+", pin["run"]),
        "pin inventory",
    )
    return mode, pin


def provenance(pin, files, kit):
    require(
        set(kit) == {"tt_submission.zip", "manifest.json", "README.md"}, "missing kit"
    )
    meta = files.pop("manifest.json")
    files.pop("README.md")
    manifest = json.loads(meta)
    require(
        digest(meta) == pin["manifest_sha256"]
        and manifest["head_sha"] == pin["revision"]
        and manifest["conclusion"] == "success"
        and manifest["run_attempt"] == 1
        and manifest["path"] == ".github/workflows/recurrence.yaml"
        and manifest["html_url"] == REPOSITORY + "/actions/runs/" + pin["run"],
        "wrong workflow",
    )
    require(
        {name: digest(data) for name, data in files.items()} == manifest["files"],
        "unverified report",
    )
    blob = kit["tt_submission.zip"]
    (item,) = [v for v in manifest["artifacts"] if v["name"] == "tt_submission"]
    require(
        "sha256:" + digest(blob) == item["digest"]
        and len(blob) == item["size_in_bytes"],
        "different original ZIP",
    )
    other = json.loads(kit["manifest.json"])
    require(
        all(
            other[k] == manifest[k]
            for k in ("conclusion", "head_sha", "html_url", "path", "run_attempt")
        )
        and other["files"] == {"tt_submission.zip": digest(blob)}
        and other["artifacts"] == [dict(item, selected=1)],
        "different kit manifest",
    )
    return manifest, files, blob


def match(issued, files, blob):
    members = from_zip(blob)
    for path in (
        "src/project.v",
        "src/config.json",
        "info.yaml",
        "docs/info.md",
        "LICENSE",
    ):
        require(issued[path] == members[path], "source mismatch " + path)
    for name, content in files.items():
        if name.startswith("submission/"):
            require(
                members["tt_" + name] == content, "artifact differs from original ZIP"
            )
    require(
        b"PASS trials=260 checks=12480 guards=37" in files["gatelevel/results.xml"],
        "incomplete feedback test",
    )


def inputs(key, fetch=False):
    side, pin = lookup(key)
    manifest, files, blob = provenance(
        pin, tree(pin["evidence"], fetch), tree(pin["kit_tree"], fetch)
    )
    forecast.check()
    _, projects = stage.designs()
    match(projects[side], files, blob)
    return pin, manifest, files, blob


def original(key):
    _, pin = lookup(key)
    for path in (
        forecast.FORECAST,
        stage.LOCK,
        p.PANEL,
        p.BASE / "plan.md",
        p.issue.LOCK,
        p.acquire.NEXT,
    ):
        old = subprocess.check_output(
            ["git", "show", pin["revision"] + ":" + str(path.relative_to(p.ROOT))],
            cwd=p.ROOT,
        )
        require(
            old == path.read_bytes(), "program or prediction absent from build source"
        )


def inspect(manifest, files):
    report = check(manifest, files, gate_count=12480, gate_trials=260)
    require(abs(report["area_um2"] - 202.08 * 313.74) < 0.5, "wrong footprint")
    base = "submission/" + TOP
    net = files[base + ".v"]
    sdc = files["final/sdc/" + TOP + ".sdc"]
    require(
        b"-period 20.0000" in sdc and b"set_clock_uncertainty 0.2500" in sdc,
        "clock mismatch",
    )
    spef = files[base + ".nom.spef"]
    sdfs = {
        c: files[f"final/sdf/nom_{n}/{TOP}__nom_{n}.sdf"] for c, (n, _) in SDF.items()
    }
    m = json.loads(files["final/metrics.json"])
    report.update(
        tiles="1x2",
        evidence="asic_implementation",
        physical=False,
        approved_for_submission=False,
        netlist=digest(net),
        sdc_sha256=digest(sdc),
        sdf_sha256={c: digest(b) for c, b in sdfs.items()},
        gate_checks=12480,
        gate_trials=260,
        guard_checks=37,
        logic_cells=m["design__instance__count__stdcell"],
        utilization=m["design__instance__utilization__stdcell"],
        electrically_eligible=True,
    )
    return report, net, sdc, spef, sdfs


def record(key, fetch=False):
    pin, manifest, files, blob = inputs(key, fetch)
    report, *rest = inspect(manifest, files)
    report.update(
        stage=key,
        run_receipt=pin,
        forecast=p.hashfile(forecast.FORECAST),
        rtl_sha256=digest(from_zip(blob)["src/project.v"]),
        kit_sha256=digest(blob),
    )
    return (report, *rest)


def repeat(key, fetch=False):
    require(key in p.SIDES, "repeat assignment")
    runs = [inputs(tag, fetch)[1:3] for tag in (key, key + "-repeat")]
    require(
        runs[0][0]["html_url"] != runs[1][0]["html_url"], "same build supplied twice"
    )
    return compare(runs, gate_count=12480, gate_trials=260)


def bind(mode, run):
    require(run.isdigit() and mode.removesuffix("-repeat") in p.SIDES, "invalid pin")

    def sha(prefix):
        return subprocess.check_output(
            ["git", "rev-parse", "origin/codex/" + prefix + "-" + run],
            text=True,
            cwd=p.ROOT,
        ).strip()

    info = sha("evidence")
    reports = tree(info)
    meta = reports["manifest.json"]
    pin = {
        "revision": json.loads(meta)["head_sha"],
        "kit_tree": sha("kit"),
        "evidence": info,
        "manifest_sha256": digest(meta),
        "run": run,
    }
    manifest, files, blob = provenance(pin, reports, tree(pin["kit_tree"]))
    _, jobs = stage.designs()
    match(jobs[mode.removesuffix("-repeat")], files, blob)
    inspect(manifest, files)
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / (mode + ".json")).open("xb") as f:
        f.write(formatted(pin))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=p.SIDES + tuple(v + "-repeat" for v in p.SIDES))
    cli.add_argument("--bind")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--compare", action="store_true")
    cli.add_argument("--record", action="store_true")
    a = cli.parse_args()
    if a.bind:
        bind(a.mode, a.bind)
    report = repeat(a.mode, a.fetch) if a.compare else record(a.mode, a.fetch)[0]
    if a.record:
        original(a.mode)
        if a.compare:
            original(a.mode + "-repeat")
    target = ROOT / (a.mode + ("-comparison" if a.compare else "-report") + ".json")
    if a.record:
        with target.open("xb") as out:
            out.write(formatted(report))
    if target.exists():
        require(target.read_bytes() == formatted(report), "hardening audit changed")
    print(formatted(report).decode())
