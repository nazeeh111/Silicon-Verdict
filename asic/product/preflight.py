"""Replay the six-word multiplier proofs and paired-pulse counterexamples."""

import argparse
import gzip
import json
import re
from pathlib import Path

from benchmark.product.sources import dump, need, sha
from characterization.library import FIVE

from . import coverage, device, proof, stage, verify

BUNDLE = coverage.OUTPUT / "preflight.json.gz"
REPORT = coverage.OUTPUT / "preflight.json"
PIN = "2a4ca1a391f656de73e10ca15bb6b26f075cbefccf3e1bf713f78582ca2d29e1"


def collect(folder):
    rows = {}
    root = folder / "mapping"
    for name in (
        "map.ys",
        "src/project.v",
        "mapped.v",
        "proof.json",
        "certificates/miter.v",
        *(
            "certificates/" + k + ext
            for k in proof.PARTS + proof.NEGATIVE
            for ext in (".ys", ".log")
        ),
    ):
        rows[name] = (root / name).read_text()
    # Keep cell totals and tool version. Exclude absolute build machine paths.
    log = (root / "map.log").read_text()
    rows["cells.txt"] = log[log.rindex("=== " + device.TOP) :]
    for key in ("exercise-rtl", "exercise-gates"):
        for k in [
            "chip.v",
            "tb.sv",
            "score.json",
            "reference.rpt",
            *(m + ".rpt" for m in verify.BAD),
        ]:
            rows[key + "/" + k] = (folder / key / k).read_text()
    buf = dump(rows)
    need(not re.search(rb"/(Users|home|private|Volumes)/", buf), "local path")
    return buf


def attest(files, model, text, n):
    root = "exercise-" + model + "/"
    score = json.loads(files[root + "score.json"])
    tb = (device.BASE / "tb.sv").read_bytes()
    wanted = f"PASS trials={n + 32} checks={64 * (n + 32)} guards=18"
    ref = files[root + "reference.rpt"]
    need(
        files[root + "chip.v"] == text
        and files[root + "tb.sv"].encode() == tb
        and ref.splitlines().count(wanted) == 1
        and "FATAL" not in ref,
        "simulation inputs or coverage",
    )
    checks = {"reference": wanted}
    for name, (address, got, expected) in verify.BAD.items():
        line = f"address {address:x} got {got:02x} expected {expected:02x}"
        log = files[root + name + ".rpt"]
        need(
            len(re.findall(r"(?m)^FATAL: tb.sv:\d+: trial\s+\d+ " + line + "$", log))
            == 1
            and "PASS" not in log,
            "wrong corruption " + name,
        )
        checks[name] = line
    expected = {
        "approved": False,
        "physical": False,
        "evidence": "functional_cell_simulation",
        "cases": n,
        "sentinels": 32,
        "reads": 64 * (n + 32),
        "guards": 18,
        "tests": checks,
        "chip": sha(text.encode()),
        "bench": sha(tb),
        "models": {k: FIVE["files"]["verilog/" + k] for k in verify.LIBRARIES},
    }
    need(dump(score) == dump(expected), "exercise discrepancy " + model)
    return score


def validate(files):
    report = json.loads(files["proof.json"])
    chip = files["src/project.v"]
    mapped = files["mapped.v"]
    witness = proof.miter(mapped)
    info = json.loads(device.BINDING.read_bytes())
    lib = FIVE["files"]["lib/" + proof.LIB.name]
    need(
        sha(chip.encode()) == report["source"] == info["rtl"]
        and sha(mapped.encode()) == report["gates"]
        and witness == files["certificates/miter.v"]
        and sha(witness.encode()) == report["miter"]
        and report["physical"] is report["approved"] is False
        and report["inputs"] == len(proof.register_map(mapped)) == 124
        and lib == report["liberty"]
        and files["map.ys"].splitlines()[-1] == "write_verilog -noattr -noexpr mapped.v"
        and re.findall(r"Chip area for module .*?:\s+([0-9.]+)", files["cells.txt"])
        == [report["area_um2"]],
        "proof binding",
    )
    need(set(report["claims"]) == set(proof.PARTS + proof.NEGATIVE), "proof inventory")
    for name, outcome in report["claims"].items():
        bad = name in proof.NEGATIVE
        tag = "model found: FAIL!" if bad else "no model found: SUCCESS!"
        flags = "-falsify" if bad else "-verify"
        entry = "certificates/" + name
        recipe = files[entry + ".ys"].splitlines()
        log = files[entry + ".log"]
        need(
            recipe[0].startswith("read_liberty -ignore_miss_func ")
            and recipe[0].endswith("/.work/cmos/lib/" + proof.LIB.name)
            and recipe[1:]
            == [
                "read_verilog -sv miter.v",
                "prep -flatten -top " + device.TOP,
                "check -assert",
                "delete -output o:* w:" + name + " %d",
                "opt_clean -purge",
                f"sat {flags} -prove {name} 0 -show-inputs",
            ]
            and outcome == ("counterexample" if bad else "proved")
            and [s.strip() for s in log.splitlines() if "SAT proof finished" in s]
            == ["SAT proof finished - " + tag],
            "failed counterexample or claim " + name,
        )
    staged = stage.assemble("mask", chip)
    binding = json.loads(stage.BIND.read_bytes())
    need(
        binding["files"]["mask"] == {k: sha(v) for k, v in staged.items()}
        and binding["controller"] == sha(device.BINDING.read_bytes()),
        "released project mismatch",
    )
    return {
        "inputs": sha(stage.BIND.read_bytes()),
        "proof": report,
        "source": attest(files, "rtl", chip, 65536),
        "mapped": attest(files, "gates", mapped, 256),
        "physical": False,
        "approved": False,
    }


def replay(folder=None):
    data = collect(folder) if folder else gzip.decompress(BUNDLE.read_bytes())
    h = sha(data)
    need(h == PIN or (folder is not None and PIN is None), "changed preflight records")
    summary = {"evidence": h, **validate(json.loads(data))}
    if folder:
        coverage.save(BUNDLE, gzip.compress(data, mtime=0), True)
    coverage.save(REPORT, dump(summary), bool(folder))
    print(
        "PREFLIGHT",
        h,
        summary["proof"]["area_um2"],
        summary["source"]["reads"],
        summary["mapped"]["reads"],
    )
    return summary


def reproduce(folder, fetch=False):
    design = stage.inspect(fetch)["mask"]
    d = device.emit(folder / "mapping", design)
    proof.mapping(d)
    for label, buf, n in (
        ("gates", (d / "mapped.v").read_bytes(), 256),
        ("rtl", design["src/project.v"], 65536),
    ):
        verify.exercise(folder / ("exercise-" + label), buf, n)
    current = validate(json.loads(collect(folder)))
    expected = replay()
    need(
        current == {k: v for k, v in expected.items() if k != "evidence"},
        "different toolchain output",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    action = p.add_mutually_exclusive_group()
    action.add_argument("--record", type=Path)
    action.add_argument("--rerun", type=Path)
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    if a.rerun:
        reproduce(a.rerun.resolve(), a.fetch)
    else:
        need(not a.fetch, "use --fetch with --rerun")
        replay(a.record)
