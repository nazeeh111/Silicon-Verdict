"""Build deterministic review packages with a separate diagnostic reconstruction."""

import json
from argparse import ArgumentParser
from pathlib import Path

from asic.accumulator import devices
from bench.mixed import catalog as dual
from bench.panels import catalog, compressed, wires
from manufacturing.kit import archive
from manufacturing.records import TOP, compare, digest, formatted, from_zip, require

from . import bounds, diagnostic, vault, verify_kit

ROOT = bounds.BASE.parents[1]
PREFIX = "silicon-verdict-panel-"
MODES = bounds.ALL_MODES


def count(mode):
    if mode in bounds.MATCHED:
        return {"gate_count": 54272, "gate_trials": 848}
    return (
        {"gate_count": 18432, "gate_trials": 288}
        if mode == "mask"
        else {"gate_count": 12480, "gate_trials": 260}
    )


def anchored(mode, raw=False, fetch=False):
    parts = vault.read(mode, raw, fetch)
    root, folder = bounds.locations(mode)
    for key in (mode, mode + "-repeat"):
        parts[f"signoff/{key}.json"] = (folder / (key + "-report.json")).read_bytes()
    parts["signoff/comparison.json"] = (
        folder / (mode + "-comparison.json")
    ).read_bytes()
    chip = from_zip(parts["original/tt_submission.zip"])
    parts["models/routed.v"] = chip[f"tt_submission/{TOP}.v"]
    if mode in bounds.MATCHED:
        mixed = ROOT / "asic/mixed"
        for item in (
            "plan.md",
            "inputs.json",
            "protocol.md",
            "records/contrasts.csv",
            "records/replication.json",
            "records/windows.json",
            f"records/{mode}/result.json",
        ):
            parts["experiment/" + item] = (mixed / item).read_bytes()
        for item in ("dsp-extract.json", "response.json"):
            parts["diagnostic/" + item] = (bounds.BASE / mode / item).read_bytes()
        for entry in (
            "plan.md",
            "sealed.json.gz",
            "summary.json",
            "recount.py",
            "records/answers.json",
            "records/feedback-orders.json",
            "records/orders.csv",
            "records/result.json",
            "records/recount.json",
        ):
            parts["experiment/orders/" + entry] = (
                ROOT / "asic/orders" / entry
            ).read_bytes()
        parts["operator/bench/mixed/catalog.json"] = dual.BOOK.read_bytes()
        parts.update(dual_operator(mode))
        for name in (
            "plan.md",
            "rational.py",
            *(
                f"records/{mode}" + suffix
                for suffix in (
                    ".json.gz",
                    "-signals.csv",
                    "-summary.json",
                    "-exact.csv",
                    "-exact.json",
                )
            ),
        ):
            parts["diagnostic/loading/" + name] = (
                ROOT / "manufacturing/loading" / name
            ).read_bytes()
    else:
        parts["experiment/forecast.json"] = (
            folder.parent
            / ("integrated-forecast.json" if mode == "mask" else "isolated.json")
        ).read_bytes()
        parts["operator/bench/panels/catalog.json"] = catalog.OUTPUT.read_bytes()
    parts["checks/panel.json"] = (root / (mode + ".json")).read_bytes()
    for section, directory, items in [
        ("checks", root / mode, ("manifest", "inventory", "deep", "drc")),
        (
            "diagnostic",
            bounds.BASE / mode,
            ("manifest", "comparisons", "density", "rectangles"),
        ),
    ]:
        for item in items:
            parts[f"{section}/{item}.json"] = (
                directory / (item + ".json")
            ).read_bytes()
    return parts


def anchors(mode, **options):
    parts = anchored(mode, **options)
    # Deflate can vary by zlib version. A digest for the actual distributed file
    # is pinned in the repository. Raw replay compares uncompressed contents.
    manifest = formatted({k: digest(v) for k, v in parts.items()})
    parts["anchors.json"] = manifest
    return parts


def review(mode, items):
    src = json.loads(items[f"signoff/{mode}.json"])
    design = json.loads(items["diagnostic/density.json"])["copy"]
    return {
        "schema": "sv-engineering-review-v1",
        "layout": mode,
        "variant": "registered_" + mode,
        "top": TOP,
        "tiles": src["tiles"],
        "process": src["process"],
        "git_source": src["commit"],
        "pdk_build": src["run"],
        "original_kit_sha256": src["kit_sha256"],
        "gate_checks": src["gate_checks"],
        "gate_trials": src["gate_trials"],
        "rtl_sha256": src["rtl_sha256"],
        "gds_sha256": src["gds_sha256"],
        "block_drc_markers": 4,
        "diagnostic_gds_sha256": design["diagnostic"],
        "diagnostic_block_drc_markers": 0,
        "diagnostic_fabrication_eligible": False,
        "forecast_sha256": src["forecast"],
        "vectors": len(
            (dual if mode in bounds.MATCHED else catalog).read(mode)["vectors"]
        ),
        "operator_authorized": False,
        "approved_for_submission": False,
        "approval_required": True,
        "evidence": "pre_silicon",
        "decision": "HOLD",
        "physical_observations": 0,
        "required_review": [
            "confirm accepted integration and fill policy, top-level DRC, antenna and LVS",
            "repeat extraction, timing, electrical and functional checks for the final geometry",
            "qualify the board, clock pair and reference path on external instruments",
            "obtain access, final quote and explicit approval to spend and submit",
            "freeze the prospective design comparison before physical testing",
        ],
    }


def dual_operator(mode):
    require(mode in bounds.MATCHED, "wrong assignment")
    modules = (
        "bench/__init__.py",
        "bench/model.py",
        "bench/recording.py",
        "bench/trace.py",
        "bench/feedback/__init__.py",
        "bench/feedback/acquire.py",
        "bench/feedback/protocol.py",
        "bench/panels/__init__.py",
        "bench/panels/estimates.py",
        *(
            "bench/crossover/" + s
            for s in (
                "__init__.py",
                "__main__.py",
                "roster.py",
                "report.py",
                "practice.py",
                "analysis.py",
                "test_crossover.py",
                "README.md",
            )
        ),
        "firmware/feedback.py",
        "firmware/mixed.py",
        "firmware/stopped.py",
        "asic/mixed/inputs.json",
    )
    for k in modules:
        yield "operator/" + k, (ROOT / k).read_bytes()
    for item in (
        "__init__.py",
        "__main__.py",
        "analysis.py",
        "catalog.py",
        "fixture.py",
        "model.py",
        "plan.py",
        "reader.py",
        "readback.py",
        "test_mixed.py",
        "wires.py",
        "wires.sv",
        "README.md",
        f"readback/{mode}/scans.txt.gz",
        f"readback/{mode}/result.json",
    ):
        yield "operator/bench/mixed/" + item, (dual.HERE / item).read_bytes()


def operator():
    for k in (
        "bench/__init__.py",
        "bench/model.py",
        "bench/trace.py",
        "bench/recording.py",
        "bench/feedback/__init__.py",
        "bench/feedback/acquire.py",
        "bench/feedback/protocol.py",
        "firmware/feedback.py",
        "firmware/matched.py",
        "firmware/mask.py",
    ):
        yield "operator/" + k, (ROOT / k).read_bytes()
    # Include only the public operator and offline examples. Lab data and
    # local copies of declarations never enter the distribution automatically.
    public = [
        "__init__.py",
        "__main__.py",
        "archive.py",
        "analysis.py",
        "catalog.py",
        "cohort.py",
        "compressed.py",
        "suites.json",
        "shared.json",
        "test_compression.py",
        "estimates.py",
        "fixture.py",
        "model.py",
        "plan.py",
        "practice.py",
        "readback.py",
        "rehearsal.py",
        "test_cohort.py",
        "test_panels.py",
        "test_swing.py",
        "wires.py",
        "wires.sv",
        "README.md",
        "cohorts.md",
        "rehearsal.json",
        *(
            f"readback/{k}/{n}"
            for k in bounds.MODES
            for n in ("result.json", "scans.txt.gz")
        ),
        *(
            f"readback/mask-{k}/{n}"
            for k in compressed.MODES
            for n in ("result.json", "scans.txt.gz")
        ),
    ]
    for name in public:
        f = wires.HERE / name
        content = f.read_bytes()
        if f.suffix == ".md":
            content = content.replace(
                b"](../../asic/",
                b"](https://github.com/nazeeh111/Silicon-Verdict/tree/main/asic/",
            )
            content = content.replace(
                b"](../../characterization/",
                b"](https://github.com/nazeeh111/Silicon-Verdict/blob/main/characterization/",
            )
            content = content.replace(
                b"](../feedback/)",
                b"](https://github.com/nazeeh111/Silicon-Verdict/tree/main/bench/feedback/)",
            )
        yield "operator/" + f.relative_to(ROOT).as_posix(), content


def package_note(mode, meta):
    program = (
        f"""python3 -m bench.mixed exercise {mode} product example
python3 -m bench.mixed exercise {mode} filter example-filter --timing-only
python3 -m bench.mixed.wires {mode} test/{mode}
python3 -m bench.mixed.readback {mode} --replay test/{mode}
python3 ../experiment/orders/recount.py
python3 ../diagnostic/loading/rational.py --layout {mode}
python3 -m bench.crossover exercise trial
python3 -m unittest bench.crossover.test_crossover"""
        if mode in bounds.MATCHED
        else f"""python3 -m bench.panels exercise {mode} example
python3 -m bench.panels.wires {mode} test/{mode}
python3 -m bench.panels.readback --layout {mode} --directory test"""
    )
    reader = "mixed" if mode in bounds.MATCHED else "panels"
    supplement = ""
    if mode in bounds.MATCHED:
        supplement = """
The [floating-node check](https://github.com/nazeeh111/Silicon-Verdict/tree/main/manufacturing/loading) recomputes the passive bare and filler loads using exact fractions. It estimates no delays. The [crossover rehearsal](operator/bench/crossover/README.md) runs synthetic tests of two assignments. This package contains one of the two original designs. A real crossover needs both on the same final integrated die, separate approvals and a new prediction freeze.
"""
    return f"""# Silicon Verdict · {mode} · engineering hold

The two unmodified Tiny Tapeout build archives and the associated 192 reports describe a 1×2 IHP SG13CMOS5L block. The original [build]({meta["pdk_build"]}) passed the recorded project prechecks. The standalone block deck reports four global density violations. A separate copy with metal fill has zero markers and matches the same transistor reference. It has no integrated-die signoff. **Keep both geometries on hold.**

The [checklist](review.json) identifies the exact original stream and the separate diagnostic copy. No hardware evidence, operating authority, payment or fabrication request is included. The layout hashes and forecast here are pre-integration records. A final comparison requires a new freeze against the actual integration.

## Verify an unpacked copy

Use a trusted digest from the publication for the outer ZIP before running its programs. From a clean directory with Python 3.12+, Icarus Verilog and Make, run

```sh
python3 verify.py --recover reports --diagnostic separate-diagnostic.gds
make -C source/test LIB=../../models
cd operator
{program}
```

The first command verifies all members and reconstructs two 96-file inventories plus the separate diagnostic GDS. Omitting both options runs checks only. The source test covers {meta["gate_trials"]} standard trials with {meta["gate_checks"]:,} byte checks. The firmware step drives all {meta["vectors"]} registered vectors through both delivered RTL and routed gates with settled logic timing. It must also detect a missing edge, extra edge and corrupted expected value. The [operator guide](operator/bench/{reader}/README.md) explains the example, archive format and independent instrumentation requirements.
{supplement}
[RTL and pinout](source/docs/info.md) · [Archived run comparison](signoff/comparison.json) · [Original DRC](checks/drc.json) · [Device controls](checks/deep.json) · [Separate metal](diagnostic/density.json) · [Full repository](https://github.com/nazeeh111/Silicon-Verdict)

The source workflow uses a manual trigger. IHP functional models under `models/` are unchanged files from the pinned public PDK. See [NOTICE](source/NOTICE), [license](source/LICENSE) and [arithmetic sources](experiment/upstream.md).
""".encode()


def workflow():
    raw = (ROOT / ".github/workflows/gds.yaml").read_text()
    require(raw.count("  push:") == raw.count("permissions:") == 1, "workflow drift")
    return (
        raw.split("  push:")[0] + "permissions:" + raw.split("permissions:")[1]
    ).encode()


def payload(mode, raw=False, fetch=False):
    parts = anchors(mode, raw=raw, fetch=fetch)
    if mode not in bounds.MATCHED:
        parts.update(operator())
    parts["source/NOTICE"] = (ROOT / "NOTICE").read_bytes() + (
        b"\nThe two unmodified functional Verilog files in models/ are Copyright 2024 IHP PDK Authors, Apache-2.0.\n"
    )
    parts["source/.github/workflows/gds.yaml"] = workflow()
    up = (ROOT / "benchmark/product/upstream.md").read_bytes()
    parts["experiment/upstream.md"] = up
    source_input = (
        "experiment/product-inputs.json"
        if mode in bounds.MATCHED
        else "experiment/inputs.json"
    )
    parts[source_input] = (ROOT / "benchmark/product/inputs.json").read_bytes()
    if mode == "mask" or mode in bounds.MATCHED:
        parts["source/NOTICE"] += b"\n" + up
    parts["verify.py"] = (bounds.BASE / "verify_kit.py").read_bytes()
    metadata = review(mode, parts)
    parts["review.json"] = formatted(metadata)
    parts["README.md"] = package_note(mode, metadata)
    parts["SHA256SUMS"] = "".join(
        f"{digest(v)}  {k}\n" for k, v in sorted(parts.items())
    ).encode()
    return parts


def verify_package(items):
    sets, diagnostic_gds = verify_kit.audit(items)
    metadata = json.loads(items["review.json"])
    mode = metadata["layout"]
    require(items == payload(mode), "package inventory differs from source")
    require(
        digest(diagnostic_gds) == metadata["diagnostic_gds_sha256"]
        and digest(items["diagnostic/manifest.json"]) == diagnostic.PINS[mode],
        "wrong separate geometry",
    )
    data = compare(
        [(json.loads(items[f"signoff/{k}-manifest.json"]), v) for k, v in sets.items()],
        **count(mode),
    )
    require(formatted(data) == items["signoff/comparison.json"], "build mismatch")
    devices.audit(mode)
    return metadata


def write(mode, dest=None, raw=False, fetch=False):
    parts = payload(mode, raw, fetch)
    metadata = verify_package(parts)
    body = archive(parts)
    require(from_zip(body) == parts, "ZIP mismatch")
    if dest:
        dest.mkdir(parents=True, exist_ok=True)
        target = dest / (PREFIX + mode + "-review.zip")
        if not target.exists():
            with target.open("xb") as f:
                f.write(body)
        require(target.read_bytes() == body, "different output file")
    print(
        mode,
        digest(body),
        len(body),
        metadata["vectors"],
        "registered commands. HOLD.",
        flush=True,
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--layout", choices=MODES)
    p.add_argument("--out", type=Path)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--raw", action="store_true")
    a = p.parse_args()
    for key in [a.layout] if a.layout else MODES:
        write(key, a.out, a.raw or a.fetch, a.fetch)
