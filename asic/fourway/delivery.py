"""Bind both subject layouts to the pre-route registration and archived TT kits."""

import argparse
import json
import re
import subprocess

from asic.deployment.delivery import provenance
from characterization.paired.search import SDF
from manufacturing.records import (
    check,
    compare,
    digest,
    formatted,
    from_zip,
    require,
    tree,
)

from . import stage as s

PINS = s.HERE / "records/launch"
DEVICES = s.HERE / "silicon-checks"
INPUT = "3aef93f0e06eb26c113887a4d2c3d605c15d5ddb6b6cf7045d585e5cce294eac"
SOURCE = "484102370f4e87eb97225cd3e4fadbb1534f0d2d"
COUNTS = {"gate_count": s.CHECKS, "gate_trials": s.TRIALS}
KEYS = tuple(s.VARIANTS) + tuple(k + "-repeat" for k in s.VARIANTS)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=s.ROOT)


def identify(key, pin):
    require(
        key in KEYS
        and set(pin) == {"revision", "run", "evidence", "kit_tree", "manifest_sha256"}
        and all(
            re.fullmatch(r"[0-9a-f]{40}", pin[k])
            for k in ("revision", "kit_tree", "evidence")
        )
        and re.fullmatch(r"[0-9a-f]{64}", pin["manifest_sha256"])
        and re.fullmatch(r"[1-9][0-9]+", pin["run"]),
        "missing or invalid implementation identity",
    )
    return key.removesuffix("-repeat")


def sources(pin):
    paths = [
        "asic/fourway/" + n
        for n in ("stage.py", "plan.md", "inputs.json", "tb.sv", "datasheet.md")
    ]
    paths.append(".github/workflows/recurrence.yaml")

    def snapshot(rev):
        return git("ls-tree", "-r", rev, "--", *paths)

    source = snapshot(SOURCE)
    require(
        len(source.splitlines()) == len(paths)
        and snapshot(pin["revision"]) == source
        and git("merge-base", "--is-ancestor", SOURCE, pin["revision"]) == b"",
        "changed registration",
    )


def inputs(key, fetch=False, provisional=None):
    pin = provisional or json.loads((PINS / (key + ".json")).read_bytes())
    mode = identify(key, pin)
    material = tree(pin["evidence"], fetch)
    archive = tree(pin["kit_tree"], fetch)
    meta, files, blob = provenance(pin, material, archive)
    require(
        digest(s.INPUTS.read_bytes()) == INPUT
        and formatted(s.registration()) == s.INPUTS.read_bytes(),
        "registered design changed",
    )
    project = s.files(mode)
    packed = from_zip(blob)
    for name in (
        "info.yaml",
        "src/project.v",
        "docs/info.md",
        "src/config.json",
        "LICENSE",
    ):
        require(packed[name] == project[name].encode(), "wrong TT source " + name)
    for name, data in files.items():
        if name.startswith("submission/"):
            require(packed["tt_" + name] == data, "different TT member " + name)
    expected = f"PASS trials={s.TRIALS} checks={s.CHECKS} guards=37".encode()
    require(expected in files["gatelevel/results.xml"], "gate stimulus changed")
    return pin, meta, files, blob


def inspect(key, group):
    pin, meta, files, blob = group
    mode = identify(key, pin)
    size = s.VARIANTS[mode][1]
    doc = check(meta, files, **COUNTS)
    w, h = s.parent.SPEC["one" if size == "1x1" else "two"]
    require(abs(doc["area_um2"] - w * h) < 0.5, "wrong outline")
    name = s.TOP
    prefix = "submission/" + name
    net = files[prefix + ".v"]
    sdc = files["final/sdc/" + name + ".sdc"]
    spef = files[prefix + ".nom.spef"]
    require(
        b"-period 20.0000" in sdc and b"set_clock_uncertainty 0.2500" in sdc,
        "unexpected clock declaration",
    )
    delays = {
        c: files[f"final/sdf/nom_{n}/{name}__nom_{n}.sdf"] for c, (n, _) in SDF.items()
    }
    metrics = json.loads(files["final/metrics.json"])
    doc.update(
        tiles=size,
        stage=key,
        evidence="asic_implementation",
        physical=False,
        approved_for_submission=False,
        qualified_for_hardware=False,
        decision="HOLD",
        run_receipt=pin,
        forecast=s.PLAN,
        source_lock=INPUT,
        methods=[s.METHODS[j] for j in s.positions(mode).values()],
        netlist=digest(net),
        rtl_sha256=digest(s.rtl(mode).encode()),
        sdc_sha256=digest(sdc),
        sdf_sha256={c: digest(v) for c, v in delays.items()},
        gate_checks=s.CHECKS,
        gate_trials=s.TRIALS,
        guard_checks=37,
        kit_sha256=digest(blob),
        logic_cells=metrics["design__instance__count__stdcell"],
        utilization=metrics["design__instance__utilization__stdcell"],
    )
    return doc, net, sdc, spef, delays


def save(file, value, record):
    if record:
        file.parent.mkdir(parents=True, exist_ok=True)
        with file.open("xb") as out:
            out.write(value)
    require(file.read_bytes() == value, "changed " + file.name)


def record(key, fetch=False):
    r = inspect(key, inputs(key, fetch))
    save(PINS / (key + "-report.json"), formatted(r[0]), False)
    return r


def bind(key, num):
    require(key in KEYS and re.fullmatch("[1-9][0-9]+", num), "invalid run")

    def commit(kind):
        return git("rev-parse", "origin/codex/" + kind + "-" + num).decode().strip()

    branch = commit("evidence")
    body = tree(branch)["manifest.json"]
    pin = {
        "revision": json.loads(body)["head_sha"],
        "evidence": branch,
        "kit_tree": commit("kit"),
        "run": num,
        "manifest_sha256": digest(body),
    }
    sources(pin)
    for k in KEYS:
        if (p := PINS / (k + ".json")).exists():
            require(json.loads(p.read_bytes())["run"] != num, "reused build")
    report = inspect(key, inputs(key, provisional=pin))[0]
    save(PINS / (key + ".json"), formatted(pin), True)
    save(PINS / (key + "-report.json"), formatted(report), True)
    return report


def compare_builds(fetch=False, mode="four", issue=False):
    require(mode in s.VARIANTS, "unknown pair")
    groups = [inputs(k, fetch)[1:3] for k in (mode, mode + "-repeat")]
    require(groups[0][0]["html_url"] != groups[1][0]["html_url"], "identical run")
    result = compare(groups, **COUNTS)
    save(PINS / (mode + "-comparison.json"), formatted(result), issue)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("key", choices=KEYS)
    p.add_argument("--bind")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--compare", action="store_true")
    p.add_argument("--issue", action="store_true")
    args = p.parse_args()
    if args.bind:
        require(not (args.fetch or args.compare or args.issue), "bind separately")
        print(bind(args.key, args.bind))
    elif args.compare:
        print(compare_builds(args.fetch, args.key, args.issue))
    else:
        require(not args.issue, "cannot rewrite a registration")
        print(record(args.key, args.fetch)[0])
