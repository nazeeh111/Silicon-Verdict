"""Build immutable review packages for the four-way designs, never submit them."""

import argparse
import json
from pathlib import Path

from asic.fourway import delivery, stage

from . import four_check
from .kit import archive
from .panels import bounds, extract, package, vault
from .records import TOP, compare, digest, formatted, from_zip, require

ROOT = bounds.BASE.parents[1]
LAYOUTS = bounds.SINGLE
PREFIX = "silicon-verdict-fourway-"
BOARD = (
    "fourway-board.json",
    "silicon-verdict-fourway.bin",
    "route.json",
    "summary.json",
    "serial.json",
    "icetime.rpt",
)
PACKAGE_FILES = (
    "bench/__init__.py",
    "bench/model.py",
    "bench/recording.py",
    "bench/trace.py",
    "bench/feedback/__init__.py",
    "bench/feedback/acquire.py",
    "bench/feedback/protocol.py",
    "bench/mixed/wires.sv",
    "firmware/feedback.py",
    "firmware/one_tile.py",
    "firmware/fourway.py",
    "fpga/four_serial.py",
    *(
        "bench/fourway/" + k
        for k in (
            "__init__.py",
            "__main__.py",
            "catalog.json",
            "catalog.py",
            "plan.py",
            "fixture.py",
            "analysis.py",
            "capture.py",
            "wires.py",
            "test_rig.py",
            "README.md",
        )
    ),
)
RESEARCH = (
    "inputs.json",
    "plan.md",
    "support.md",
    "independent.py",
    "records/support.json.gz",
    "records/outcome.json",
    "records/accounting.json",
    "records/queries/summary.json",
    "records/queries/independent.json",
    "records/queries/four/four-result.json",
    "records/queries/exchange4/exchange4-result.json",
    "records/queries/containment.json",
)
DIAGNOSTIC = (
    "manifest",
    "density",
    "rectangles",
    "comparisons",
    "response",
    "dsp-extract",
)


def note(mode, proposal):
    return f"""# Silicon Verdict four-way {mode} · engineering hold

This is a pre-silicon engineering review of the one-tile 21A + 25Q feedback bank. Neither the unmodified Tiny Tapeout archives nor a modified copy may be submitted on the strength of this kit. Both original runs retain four standalone rule markers. Each diagram, timing record and delay query pertains to the original layout. The separate {proposal} diagnostic uses the exploratory filler assumptions and has zero standalone markers. No integrated density disposition, post-fill timing closure, calibrated physical pulse pair or fabrication authorization accompanies this kit.

Use Python 3.12 or newer. From the extracted folder, check the outer download hash against the published release first. A self-checker by itself cannot authenticate an untrusted distribution.

```sh
python3 verify.py
python3 verify.py --recover reports --diagnostic separate-diagnostic.gds
python3 experiment/independent.py
make -C source/test
cd operator
python3 -m unittest bench.fourway.test_rig
python3 -m bench.fourway exercise {mode} exercise
python3 -m bench.fourway.wires {mode} bus-check
python3 fpga/four_serial.py {mode}
```

`verify.py --gate` returns 2 for an intact kit on hold. Recovery recreates two 96-file report trees in a new directory. Diagnostic GDS is created only on explicit request and has a different hash. Run the bus test with Icarus Verilog and the included IHP Verilog models. Failures injected into the preload and clock count must be detected. The independent reader recomputes the model interval scores. It assumes the exact-path labels in the two archived output tables. The full public repository also verifies the original reports, gates, paths and graphs.

`original/tt_submission.zip` and `original/repeat.zip` are the unchanged public build archives. `source/` is the individual project tree with a manual build workflow. `checks/` retains layout, schematic and deliberate mutation results. `diagnostic/` contains an entirely separate layout experiment, including its extraction metadata and capacitance evidence. The original timing file must never be used as post-fill timing. `operator/` has the frozen input menu, stopped firmware and offline demonstrations. See `operator/bench/fourway/README.md` for the independent-calibration and prediction contract. Its examples use invented waveforms and never open a port. No laboratory or hardware result is claimed.

The FPGA image models the state machine internally at a 12 MHz target. The offline demo replays serial simulations of the decoded image. The optional serial reader requires independent board identification. A board cannot substitute for an IHP timing observation.

[Protocol and latest decisions](https://github.com/nazeeh111/Silicon-Verdict/tree/main/asic/fourway) · [Independent replication](https://github.com/nazeeh111/Silicon-Verdict/issues/1)
""".encode()


def content(mode, raw=False, fetch=False):
    require(mode in LAYOUTS, "unknown assignment")
    parts = vault.read(mode, raw, fetch)
    root, folder = bounds.locations(mode)
    for name in (mode, mode + "-repeat"):
        parts["signoff/" + name + ".json"] = (
            folder / (name + "-report.json")
        ).read_bytes()
    parts["signoff/comparison.json"] = (
        folder / (mode + "-comparison.json")
    ).read_bytes()
    initial = from_zip(parts["original/tt_submission.zip"])
    parts["models/routed.v"] = initial[f"tt_submission/{TOP}.v"]
    source = json.loads(parts["signoff/" + mode + ".json"])
    parts["checks/panel.json"] = (root / (mode + ".json")).read_bytes()
    for name in ("manifest", "inventory", "drc", "deep"):
        parts["checks/" + name + ".json"] = (
            root / mode / (name + ".json")
        ).read_bytes()
    selected = "edge-four" if mode == "four" else "fine-exchange4"
    _, diagnostic, _ = extract.stage(selected)
    for name in DIAGNOSTIC:
        parts["diagnostic/" + name + ".json"] = (
            diagnostic / (name + ".json")
        ).read_bytes()
    for name in (
        "abutting.json",
        "single.json",
        "single.md",
        "repair.md",
        "pairing.md",
        "extraction.md",
    ):
        parts["diagnostic/" + name] = (bounds.BASE / name).read_bytes()
    for name in (
        "network.json.gz",
        "process-path-loads.json",
        "signals.csv",
        "exact.csv",
        "summary.json",
    ):
        parts["diagnostic/loading/" + name] = (
            ROOT / "manufacturing/loading/single" / selected / name
        ).read_bytes()
    for name in PACKAGE_FILES:
        parts["operator/" + name] = (ROOT / name).read_bytes()
    for name in RESEARCH:
        parts["experiment/" + name] = (stage.HERE / name).read_bytes()
    for name in BOARD:
        rel = "fpga/four-evidence/linux-x64/" + mode + "/" + name
        parts["operator/" + rel] = (ROOT / rel).read_bytes()
    parts["operator/firmware/__init__.py"] = b'"""Four-way experiment firmware."""\n'
    parts["source/.github/workflows/gds.yaml"] = package.workflow()
    parts["source/NOTICE"] = (ROOT / "NOTICE").read_bytes() + (
        b"\nThe two unmodified models in models/ are Copyright 2024 IHP PDK Authors, Apache-2.0.\n"
    )
    parts["report_checks.py"] = (bounds.BASE / "verify_kit.py").read_bytes()
    parts["README.md"] = note(mode, selected)
    data = json.loads(parts["diagnostic/density.json"])["copy"]
    meta = {
        "layout": mode,
        "top": TOP,
        "schema": "sv-four-kit-1",
        "tiles": "1x1",
        "process": source["process"],
        "decision": "HOLD",
        "approved_for_submission": False,
        "physical_observations": 0,
        "operator_authorized": False,
        "evidence": "pre_silicon",
        "original_kit_sha256": source["kit_sha256"],
        "gds_sha256": source["gds_sha256"],
        "git_source": source["commit"],
        "pdk_build": source["run"],
        "gate_checks": source["gate_checks"],
        "gate_trials": source["gate_trials"],
        "rtl_sha256": source["rtl_sha256"],
        "block_drc_markers": 4,
        "diagnostic_gds_sha256": data["diagnostic"],
        "diagnostic_block_drc_markers": 0,
        "boundary_allowance_nm": data["layers"]["M2"].get("edge_nm", 420),
        "fpga_bin_sha256": digest(
            parts[
                f"operator/fpga/four-evidence/linux-x64/{mode}/silicon-verdict-fourway.bin"
            ]
        ),
        "approval_required": True,
        "diagnostic_fabrication_eligible": False,
        "vectors": 851,
    }
    parts["review.json"] = formatted(meta)
    parts["anchors.json"] = formatted({k: digest(v) for k, v in parts.items()})
    return parts


def payload(mode, raw=False, fetch=False):
    parts = content(mode, raw, fetch)
    parts["verify.py"] = Path(four_check.__file__).read_bytes()
    parts["SHA256SUMS"] = "".join(
        f"{digest(v)}  {k}\n" for k, v in sorted(parts.items())
    ).encode()
    return parts


def verify_package(parts):
    group, copy = four_check.audit(parts)
    meta = json.loads(parts["review.json"])
    mode = meta["layout"]
    require(parts == payload(mode), "inventory drift")
    result = compare(
        [
            (json.loads(parts[f"signoff/{k}-manifest.json"]), files)
            for k, files in group.items()
        ],
        **delivery.COUNTS,
    )
    require(
        formatted(result) == parts["signoff/comparison.json"]
        and meta["diagnostic_gds_sha256"] == digest(copy),
        "different build",
    )
    return meta


def write(mode, dest, raw=False, fetch=False):
    items = payload(mode, raw, fetch)
    verify_package(items)
    body = archive(items)
    require(from_zip(body) == items, "kit integrity")
    if dest:
        dest.mkdir(parents=True, exist_ok=True)
        file = dest / (PREFIX + mode + "-review.zip")
        if not file.exists():
            with file.open("xb") as out:
                out.write(body)
        require(file.read_bytes() == body, "changed package")
    print(mode, len(body), digest(body), "HOLD", flush=True)
    return body


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path)
    p.add_argument("--layout", choices=LAYOUTS)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    for item in (args.layout,) if args.layout else LAYOUTS:
        write(item, args.out, args.raw, args.fetch)
