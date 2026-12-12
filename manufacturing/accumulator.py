"""Build or check the one-tile review kit. Never submit, order or program."""

import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys

from asic.accumulator import devices, evidence, study
from asic.accumulator.stage import BASE, ROOT, TOP, project
from bench import accumulator as controller
from bench.grid_demo import settings
from .kit import archive
from .records import digest, formatted, from_zip, require

NAME = "silicon-verdict-accumulator-review.zip"
STORE = Path(__file__).resolve().parent / "feedback"
TAG = "area"


def check():
    design = json.loads((BASE / TAG / "design.json").read_bytes())
    label = BASE / "repeated-area.json"
    repeated = json.loads(label.read_bytes())
    ids = [
        json.loads((BASE / "input" / (k + ".json")).read_bytes())
        for k in ("area", "area-repeat")
    ]
    require(
        len(repeated["builds"]) == 2
        and ids[0]["run"] != ids[1]["run"]
        and all(
            b["commit"] == m["revision"] and b["run"].endswith("/" + m["run"])
            for b, m in zip(repeated["builds"], ids)
        )
        and repeated["exact_files"] == 80
        and repeated["total_files"] == 96
        and len(repeated["metadata_differences"]) == 16,
        "repeat overclaim",
    )
    blob = (STORE / "tt_submission.zip").read_bytes()
    require(digest(blob) == design["kit_sha256"], "changed official kit")
    src = project(TAG)
    old = from_zip(blob)
    for name in (
        "LICENSE",
        "src/project.v",
        "src/config.json",
        "info.yaml",
        "docs/info.md",
    ):
        require(src[name].encode() == old[name], "staged source differs " + name)
    prefix = "tt_submission/" + TOP
    for key, ext in (
        ("gds_sha256", ".gds"),
        ("netlist", ".v"),
        ("spef_sha256", ".nom.spef"),
    ):
        require(digest(old[prefix + ext]) == design[key], "changed design " + ext)
    require(
        design["gds_sha256"] == repeated["builds"][0]["gds_sha256"]
        and design["electrically_eligible"]
        and design["approved_for_submission"] is False,
        "wrong review identity",
    )
    require(
        study.prior("delay") == study.registration()["trials"], "different commitment"
    )
    devices.audit(TAG)
    screen = json.loads((BASE / "silicon-checks/area/drc.json").read_bytes())
    require(
        screen["decision"] == "HOLD"
        and screen["markers"] == 4
        and screen["gds"] == design["gds_sha256"]
        and set(screen["violations"]) == {"M2.j", "M3.j", "M4.j", "TM1.c"},
        "do not suppress density markers",
    )
    print("One tile, 80/96 files exact, 16 metadata differences. Integration HOLD.")
    return blob, design


def payload():
    blob, design = check()
    src = project(TAG)
    products = {"source/" + k: body.encode() for k, body in src.items()}
    products["original/tt_submission.zip"] = blob
    products["source/NOTICE"] = (ROOT / "NOTICE").read_bytes()
    flow = (ROOT / ".github/workflows/gds.yaml").read_text()
    require(
        flow.count("  push:") == flow.count("permissions:") == 1, "workflow changed"
    )
    workflow = (
        flow.split("  push:", 1)[0] + "permissions:" + flow.split("permissions:", 1)[1]
    )
    products["source/.github/workflows/gds.yaml"] = workflow.replace(
        "IHP physical verification", "One-tile IHP implementation"
    ).encode()
    for path in (
        "repeated-area.json",
        "input/area.json",
        "input/area-repeat.json",
        "plan.md",
        "clock.md",
        "lock.json",
        "feedback-bus.json",
        "schedule.json",
        "silicon-checks/area.json",
        "silicon-checks/area/drc.json",
        "silicon-checks/area/inventory.json",
        "silicon-checks/area/deep.json",
        "silicon-checks/area/manifest.json",
        "area/manifest.json",
        *(f"area/{key}.json" for key in study.FILES),
    ):
        products["operator/asic/accumulator/" + path] = (BASE / path).read_bytes()
    for file in (
        "bench/__init__.py",
        "bench/accumulator.py",
        "bench/accumulator.md",
        "bench/model.py",
        "bench/phase.py",
        "bench/phase_stream.py",
        "bench/toggle.py",
        "firmware/accumulator.py",
        "firmware/phase_controller.py",
    ):
        products["operator/" + file] = (ROOT / file).read_bytes()
    cfg = settings("example", [50, 100, 150, 200])
    single = cfg.pop("scope")
    cfg["scope"] = {k: single for k in ("rise", "fall")}
    policy = b"File format example only. No physical instrument or device.\n"
    freeze = controller.bind(cfg, policy, fixture=True)
    products["operator/example.json"] = (controller.dumps(freeze) + "\n").encode()
    products["operator/example.txt"] = policy
    products["review.json"] = formatted(
        dict(
            schema="sv-engineering-review-v1",
            variant="accumulator",
            top=TOP,
            tiles="1x1",
            gds_sha256=design["gds_sha256"],
            process=design["process"],
            original_kit_sha256=digest(blob),
            git_source=design["commit"],
            pdk_build=design["run"],
            evidence="pre_silicon",
            physical_observations=0,
            approved_for_submission=False,
            decision="HOLD",
            block_drc_markers=4,
            required=[
                "full-chip integration, density and re-extraction decision",
                "post-integration verification and current shuttle rules",
                "qualified lab and operating procedure",
                "forecast on final geometry",
                "explicit owner approval for a quoted purchase or submission",
            ],
        )
    )
    products["README.md"] = f"""# One-tile feedback macro · HOLD

Do not order or submit this research package. The layout passes the archived
shuttle precheck, and a hierarchical device comparison matched. Four minimum
global density markers remain in the standalone block at M2, M3, M4 and TM1.
See operator/asic/accumulator/silicon-checks/area/drc.json and review.json.
A complete integrated chip needs its own review.

Verify SHA256SUMS against a trusted external copy first. The original archive
from the [hardening workflow]({design["run"]}) is included unchanged. GDS hash
`{design["gds_sha256"]}`. Run `make -C source/test` to exercise 260 data trials
and 37 guard checks. The manual source workflow generates a macro only.

The controller is an offline adapter interface. Run this test from operator
with Python 3.12 or newer. The 40 fixture commands include separate references
for both edge directions. These settings and timings are invented.

```sh
python3 -m bench.accumulator compile example.json > commands.jsonl
```

Read the [full project](https://github.com/nazeeh111/Silicon-Verdict) for the
provenance of every view, integration constraints and measurement procedure.
""".encode()
    from .devices.review import attach

    attach(products)
    products["SHA256SUMS"] = "".join(
        f"{digest(raw)}  {name}\n" for name, raw in sorted(products.items())
    ).encode()
    verify_package(products)
    return products


def verify_package(parts):
    from .devices.review import verify_package as verify_devices

    verify_devices(parts)
    info = json.loads(parts["review.json"])
    prefix = "operator/asic/accumulator/"
    drc = json.loads(parts[prefix + "silicon-checks/area/drc.json"])
    require(
        info["decision"] == "HOLD"
        and info["block_drc_markers"] == drc["markers"] == 4
        and info["gds_sha256"] == drc["gds"]
        and info["approved_for_submission"] is False,
        "wrong readiness",
    )
    lock = json.loads(parts[prefix + "lock.json"])
    require(
        lock["gds_sha256"] == info["gds_sha256"]
        and lock["approval"] is False
        and lock["physical"] is False,
        "wrong lead prediction",
    )
    for name, h in lock["files"].items():
        require(
            digest(parts[prefix + "area/" + name + ".json"]) == h,
            "wrong registered outcome",
        )
    require(
        json.loads(parts["operator/example.json"])["evidence"] == "accumulator_fixture",
        "example must not be hardware data",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()
    with redirect_stdout(sys.stderr):
        if args.fetch or args.raw:
            repeat = evidence.repeated(TAG, args.fetch)
            require(
                formatted(repeat) == (BASE / "repeated-area.json").read_bytes(),
                "repeat changed",
            )
            require(evidence.inputs(TAG)[3] == check()[0], "unpublished kit")
        if not args.out:
            check()
        else:
            parts = payload()
            content = archive(parts)
            require(from_zip(content) == parts, "round trip")
            args.out.mkdir(exist_ok=True, parents=True)
            dest = args.out / NAME
            if not dest.exists():
                with dest.open("xb") as out:
                    out.write(content)
            require(dest.read_bytes() == content, "choose another output")
    if args.out:
        print(digest(content), NAME)
