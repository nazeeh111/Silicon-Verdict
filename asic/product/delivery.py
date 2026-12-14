"""Recover and qualify the declared programmable product layout and its exact ZIP."""

import argparse
import json
import re
import subprocess

from asic.deployment.delivery import provenance
from benchmark.product.sources import ROOT, dump, need, put, sha
from characterization.paired.search import SDF
from manufacturing.records import check, compare, formatted, from_zip, tree

from . import coverage, device, forecast, stage

PINS = coverage.OUTPUT / "launch"
DEVICES = device.BASE / "silicon-checks"
SIZES = {"mask": (202.08, 313.74), "maskwide": (419.52, 313.74)}
COUNTS = {"gate_count": 18432, "gate_trials": 288}
TOP = device.TOP


def sources(key, pin):
    mode = key.removesuffix("-repeat")
    forecast.allowed(mode)
    need(
        set(pin) == {"revision", "kit_tree", "evidence", "manifest_sha256", "run"}
        and all(
            re.fullmatch(r"[a-f0-9]{40}", pin[k])
            for k in ("revision", "kit_tree", "evidence")
        )
        and re.fullmatch("[1-9][0-9]+", pin["run"])
        and re.fullmatch("[a-f0-9]{64}", pin["manifest_sha256"]),
        "pin format",
    )
    return mode


def original(pin):
    files = [
        forecast.OUTPUT,
        device.BINDING,
        stage.BIND,
        forecast.preflight.REPORT,
        device.BASE / "plan.md",
        device.BASE / "protocol.md",
        device.BASE / "activation.md",
        device.BASE / "tb.sv",
        device.BASE / "stage.py",
        device.BASE / "device.py",
        ROOT / "benchmark/product/records/before.json",
        ROOT / "benchmark/product/records/outcome.json",
    ]
    for p in files:
        buf = subprocess.check_output(
            ["git", "show", pin["revision"] + ":" + p.relative_to(ROOT).as_posix()],
            cwd=ROOT,
        )
        need(buf == p.read_bytes(), "missing pre-layout input " + p.name)


def match(kit, files, blob):
    received = from_zip(blob)
    for path in (
        "src/project.v",
        "src/config.json",
        "info.yaml",
        "docs/info.md",
        "LICENSE",
    ):
        need(received[path] == kit[path], "staged source mismatch " + path)
    for name, data in files.items():
        if name.startswith("submission/"):
            need(received["tt_" + name] == data, "altered original deliverable " + name)
    need(
        b"PASS trials=288 checks=18432 guards=18" in files["gatelevel/results.xml"],
        "missing gate exercise",
    )


def inputs(key, fetch=False, provisional=None):
    pin = provisional or json.loads((PINS / (key + ".json")).read_bytes())
    mode = sources(key, pin)
    meta, files, blob = provenance(
        pin, tree(pin["evidence"], fetch), tree(pin["kit_tree"], fetch)
    )
    _, projects = forecast.check()
    match(projects[mode], files, blob)
    return pin, meta, files, blob


def inspect(key, artifacts):
    pin, meta, files, blob = artifacts
    mode = sources(key, pin)
    report = check(meta, files, **COUNTS)
    width, height = SIZES[mode]
    need(abs(report["area_um2"] - width * height) < 0.5, "wrong footprint")
    base = "submission/" + TOP
    net = files[base + ".v"]
    sdc = files["final/sdc/" + TOP + ".sdc"]
    need(
        b"-period 20.0000" in sdc and b"set_clock_uncertainty 0.2500" in sdc,
        "clock constraint",
    )
    spef = files[base + ".nom.spef"]
    sdfs = {
        c: files[f"final/sdf/nom_{n}/{TOP}__nom_{n}.sdf"] for c, (n, _) in SDF.items()
    }
    metrics = json.loads(files["final/metrics.json"])
    report.update(
        tiles=stage.TARGETS[mode],
        evidence="asic_implementation",
        physical=False,
        approved_for_submission=False,
        stage=key,
        run_receipt=pin,
        forecast=forecast.PIN,
        netlist=sha(net),
        rtl_sha256=sha(from_zip(blob)["src/project.v"]),
        sdc_sha256=sha(sdc),
        sdf_sha256={c: sha(v) for c, v in sdfs.items()},
        gate_checks=COUNTS["gate_count"],
        gate_trials=COUNTS["gate_trials"],
        guard_checks=18,
        kit_sha256=sha(blob),
        logic_cells=metrics["design__instance__count__stdcell"],
        utilization=metrics["design__instance__utilization__stdcell"],
        electrically_eligible=True,
    )
    return report, net, sdc, spef, sdfs


def record(key, fetch=False):
    data = inspect(key, inputs(key, fetch))
    need(
        (PINS / (key + "-report.json")).read_bytes() == formatted(data[0]),
        "wrong delivery summary",
    )
    return data


def bind(key, rid):
    need(re.fullmatch("[1-9][0-9]+", rid), "numeric run ID")

    def git(label):
        return subprocess.check_output(
            ["git", "rev-parse", "origin/codex/" + label + "-" + rid],
            cwd=ROOT,
            text=True,
        ).strip()

    revision = git("evidence")
    manifest = tree(revision)["manifest.json"]
    pin = {
        "revision": json.loads(manifest)["head_sha"],
        "kit_tree": git("kit"),
        "evidence": revision,
        "manifest_sha256": sha(manifest),
        "run": rid,
    }
    original(pin)
    report = inspect(key, inputs(key, provisional=pin))[0]
    need(
        not any((PINS / (key + x)).exists() for x in (".json", "-report.json")),
        "already bound",
    )
    put(PINS / (key + ".json"), dump(pin))
    put(PINS / (key + "-report.json"), formatted(report))


def repeat(key, fetch=False):
    need(key in stage.TARGETS, "two different launches required")
    results = [inputs(k, fetch)[1:3] for k in (key, key + "-repeat")]
    need(results[0][0]["html_url"] != results[1][0]["html_url"], "reused run")
    return compare(results, **COUNTS)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "key",
        choices=tuple(stage.TARGETS) + tuple(k + "-repeat" for k in stage.TARGETS),
    )
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--bind")
    action.add_argument("--compare", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--record", action="store_true")
    a = cli.parse_args()
    if a.bind:
        bind(a.key, a.bind)
    if a.compare:
        report = repeat(a.key, a.fetch)
        coverage.save(PINS / (a.key + "-comparison.json"), formatted(report), a.record)
    else:
        report = record(a.key, a.fetch)[0]
        if a.record:
            original(report["run_receipt"])
    print(formatted(report).decode())
