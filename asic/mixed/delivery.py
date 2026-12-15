"""Match the exact committed inputs to a public Tiny Tapeout build. Keep the engineering hold."""

import argparse
import json
import re
import subprocess

from asic.deployment.delivery import provenance
from characterization.paired.search import SDF
from manufacturing.records import check, compare, from_zip, tree

from . import design as d
from .design import digest, formatted, require

PINS = d.HERE / "records/launch"
DEVICES = d.HERE / "silicon-checks"
KEYS = (*d.MODES, "mixed-repeat", "swapped-repeat")
COUNTS = {"gate_count": 54272, "gate_trials": 848}


def identify(key, pin):
    mode = key.removesuffix("-repeat")
    require(
        key in KEYS
        and set(pin) == {"revision", "kit_tree", "evidence", "manifest_sha256", "run"}
        and all(
            re.fullmatch("[a-f0-9]{40}", pin[k])
            for k in ("revision", "kit_tree", "evidence")
        )
        and re.fullmatch("[a-f0-9]{64}", pin["manifest_sha256"])
        and re.fullmatch("[1-9][0-9]+", pin["run"]),
        "launch binding",
    )
    return mode


def original(pin):
    for filename in ("plan.md", "design.py", "inputs.json", "tb.sv", "protocol.md"):
        data = subprocess.check_output(
            ["git", "show", pin["revision"] + ":asic/mixed/" + filename], cwd=d.ROOT
        )
        require(
            data == (d.HERE / filename).read_bytes(),
            "different pre-layout file " + filename,
        )


def inputs(key, fetch=False, provisional=None):
    pin = provisional or json.loads((PINS / (key + ".json")).read_bytes())
    mode = identify(key, pin)
    meta, files, blob = provenance(
        pin, tree(pin["evidence"], fetch), tree(pin["kit_tree"], fetch)
    )
    d.check()
    expected = d.project(mode)
    packed = from_zip(blob)
    for filename in (
        "info.yaml",
        "docs/info.md",
        "src/project.v",
        "src/config.json",
        "LICENSE",
    ):
        require(packed[filename] == expected[filename], "different source " + filename)
    for label, contents in files.items():
        if label.startswith("submission/"):
            require(
                packed["tt_" + label] == contents, "different stream member " + label
            )
    require(
        b"PASS trials=848 checks=54272 guards=18" in files["gatelevel/results.xml"],
        "missing pulse checks",
    )
    return pin, meta, files, blob


def inspect(key, group):
    pin, meta, files, blob = group
    mode = identify(key, pin)
    doc = check(meta, files, **COUNTS)
    require(abs(doc["area_um2"] - 202.08 * 313.74) < 0.5, "wrong outline")
    prefix = "submission/" + d.TOP
    net = files[prefix + ".v"]
    sdc = files["final/sdc/" + d.TOP + ".sdc"]
    spef = files[prefix + ".nom.spef"]
    require(
        b"-period 20.0000" in sdc and b"set_clock_uncertainty 0.2500" in sdc,
        "clock changed",
    )
    sdfs = {
        c: files[f"final/sdf/nom_{n}/{d.TOP}__nom_{n}.sdf"] for c, (n, _) in SDF.items()
    }
    metrics = json.loads(files["final/metrics.json"])
    doc.update(
        tiles="1x2",
        evidence="asic_implementation",
        physical=False,
        approved_for_submission=False,
        qualified_for_hardware=False,
        decision="HOLD",
        stage=key,
        run_receipt=pin,
        forecast=d.PLAN,
        source_lock=d.PIN,
        methods=[d.METHODS[j] for j in d.ORDER[mode]],
        netlist=digest(net),
        rtl_sha256=digest(d.rtl(mode)),
        sdc_sha256=digest(sdc),
        sdf_sha256={k: digest(v) for k, v in sdfs.items()},
        gate_checks=COUNTS["gate_count"],
        gate_trials=COUNTS["gate_trials"],
        guard_checks=18,
        kit_sha256=digest(blob),
        logic_cells=metrics["design__instance__count__stdcell"],
        utilization=metrics["design__instance__utilization__stdcell"],
    )
    return doc, net, sdc, spef, sdfs


def record(key, fetch=False):
    group = inputs(key, fetch)
    result = inspect(key, group)
    require(
        (PINS / (key + "-report.json")).read_bytes() == formatted(result[0]),
        "changed launch report",
    )
    return result


def bind(key, run):
    require(key in KEYS and re.fullmatch("[1-9][0-9]+", run), "unknown design")

    def commit(kind):
        return subprocess.check_output(
            ["git", "rev-parse", "origin/codex/" + kind + "-" + run],
            cwd=d.ROOT,
            text=True,
        ).strip()

    ref = commit("evidence")
    body = tree(ref)["manifest.json"]
    pin = {
        "revision": json.loads(body)["head_sha"],
        "evidence": ref,
        "kit_tree": commit("kit"),
        "run": run,
        "manifest_sha256": digest(body),
    }
    original(pin)
    for other in KEYS:
        f = PINS / (other + ".json")
        if f.exists():
            require(json.loads(f.read_bytes())["run"] != run, "repeated workflow")
    report = inspect(key, inputs(key, provisional=pin))[0]
    d.write(PINS / (key + ".json"), formatted(pin))
    d.write(PINS / (key + "-report.json"), formatted(report))


def compare_builds(fetch=False, mode="mixed"):
    require(mode in d.MODES, "initial layout required")
    groups = [inputs(k, fetch)[1:3] for k in (mode, mode + "-repeat")]
    require(groups[0][0]["html_url"] != groups[1][0]["html_url"], "same run")
    return compare(groups, **COUNTS)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("key", choices=KEYS)
    p.add_argument("--bind")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--compare", action="store_true")
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    if args.bind:
        bind(args.key, args.bind)
    if args.compare:
        require(args.key in d.MODES, "primary key only")
        result = compare_builds(args.fetch, args.key)
        path = PINS / (args.key + "-comparison.json")
        if args.record:
            d.write(path, formatted(result))
        require(path.read_bytes() == formatted(result), "rebuild changed")
    else:
        result = record(args.key, args.fetch)[0]
    print(formatted(result).decode())
