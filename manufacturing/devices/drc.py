"""Inventory every marker from the pinned PDK runner, including unsuccessful checks."""

import argparse
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

from manufacturing.records import REV, TOP, digest, formatted, require, verify

from .run import TOOL
from .schematic import HERE
from .sources import GDS, MODELS, binding, original

RUNNER = "7bf5ee6f150e9e4704cc75bd61085eeed25e34b8aa8e176aedb82f6e59a5d8eb"
MAIN = "44956c78b4e66b495e830d4b58fe062bd6af8d7f593c0c183f0f72f2b8d288b6"
OUT = HERE.parents[1] / "build/drc"
FOOTPRINTS = {
    **dict.fromkeys(("area", "area1", "area2", "area3", "delay", "clock35"), "1x1"),
    **dict.fromkeys(("two", "base", "exchange", "mask", "mixed", "swapped"), "1x2"),
    "maskwide": "2x2",
    "four": "1x1",
    "exchange4": "1x1",
    "fourwide": "1x2",
    "exchange4wide": "1x2",
    "offset": "1x1",
    **dict.fromkeys(("carrytile", "carryfliptile", "carryrace", "carryfliprace", "carrybase", "carryflipbase"), "1x1"),
    **dict.fromkeys(("offsetwide", "offsetswapwide", "carryspan", "carryflipspan"), "1x2"),
    **dict.fromkeys(("carrysquare", "carryflipsquare", "carryseven", "carryflipseven", "carryspace", "carryflipspace"), "2x2"),
    **dict.fromkeys(("carryjoint", "carryflipjoint", "carryjoint60", "carryflipjoint60"), "2x2"),
}


def inventory(raw):
    root = ET.fromstring(raw)
    require(
        root.tag == "report-database" and root.find("items") is not None,
        "missing result data",
    )
    categories = [v.findtext("name") for v in root.findall(".//categories/category")]
    require(len(categories) > 0 and all(categories), "missing rule list")
    counts = defaultdict(Counter)
    descriptions = {}
    for v in root.findall(".//categories/category"):
        name = v.findtext("name")
        descriptions[name] = " ".join((v.findtext("description") or "").split())
    hashes = []
    for item in root.findall("./items/item"):
        cell = item.findtext("cell")
        rule = item.findtext("category").replace("'", "")
        require(cell and rule, "unidentified marker")
        counts[rule][cell] += 1
        hashes.append(
            digest(
                formatted(
                    [
                        cell,
                        rule,
                        sorted(s.text or "" for s in item.findall("values/value")),
                    ]
                )
            )
        )
    return {
        "category_instances": len(categories),
        "category_names_sha256": digest(formatted(sorted(categories))),
        "markers": len(hashes),
        "violations": {k: dict(v) for k, v in counts.items()},
        "descriptions": {k: descriptions.get(k, "") for k in counts},
        "marker_sha256": digest(formatted(sorted(hashes))),
    }


def record(label, pdk, fetch, *, delivered=None):
    top = OUT / label
    top.mkdir(parents=True, exist_ok=False)
    if delivered is None:
        source = binding(label)[1]
        gds = verify()[0][1][GDS] if label == "sv1" else original(label, fetch)[GDS]
    else:
        source, gds = delivered
        require(
            label == "accumulator_" + source["stage"]
            and source["stage"] in FOOTPRINTS
            and source["tiles"] == FOOTPRINTS[source["stage"]]
            and source["physical"] is source["approved_for_submission"] is False
            and source["process"]["PDK_VERSION"] == REV,
            "unexpected feedback macro footprint",
        )
    require(digest(gds) == source["gds_sha256"], "GDS changed")
    return run_deck(label, pdk, top, source["run"], gds)


def run_deck(label, pdk, top, source_run, gds, *, diagnostic=False):
    """Use identical flags on original records and explicitly separated diagnostics."""
    path = top / ("diagnostic.gds" if diagnostic else "original.gds")
    path.write_bytes(gds)
    runner = pdk / "ihp-sg13cmos5l/libs.tech/klayout/tech/drc/run_drc.py"
    require(
        digest(runner.read_bytes()) == RUNNER
        and digest((runner.parent / "ihp-sg13cmos5l.drc").read_bytes()) == MAIN,
        "untrusted runner",
    )
    flags = [
        "--path",
        str(path),
        "--topcell",
        TOP,
        "--run_mode",
        "deep",
        "--antenna",
        "--density_thr",
        "1",
        "--mp",
        "1",
        "--run_dir",
        str(top),
    ]
    print("Running complete block DRC", label, digest(gds), flush=True)
    proc = subprocess.run(
        [sys.executable, str(runner), *flags],
        capture_output=True,
        text=True,
        timeout=900,
        check=False,
    )
    log = proc.stdout + "\n" + proc.stderr
    (top / "process.log").write_text(log)
    print("Runner exit", proc.returncode, flush=True)
    for line in log.splitlines():
        if any(
            s in line
            for s in (
                "Using DRC JSON",
                "DRC Check",
                "Violated rules",
                "Minimum DRC",
                "Completed running",
            )
        ):
            print(line[:520], flush=True)
    if "KLayout DRC Check" not in log:
        # Report the first low-level failure as well as the Python wrapper.
        print(log[log.rfind("Minimum DRC enabled:") :][:1300], flush=True)
        for k, line in enumerate(log.splitlines()):
            if any(
                t in line.lower()
                for t in ("segmentation", "signal", "error:", "assertion", "fatal")
            ):
                print(
                    "\n".join(log.splitlines()[max(0, k - 6) : k + 12])[:2600],
                    flush=True,
                )
                break
        print(log[-2300:], flush=True)
    require(
        proc.returncode in (0, 1)
        and "Total DRC Run time:" in log
        and "Minimum DRC enabled: false" in log
        and all(
            f"Completed running {name} checks." in log
            for name in ("Antenna", "Density", "Sg13cmos5l_maximal")
        ),
        "incomplete deck execution",
    )
    (merged,) = top.glob("*_full.lyrdb")
    result = inventory(merged.read_bytes())
    violated = result["markers"] > 0
    message = "KLayout DRC Check " + ("Failed:" if violated else "Passed:")
    require(
        proc.returncode == int(violated) and message in log,
        "marker outcome disagrees with CLI",
    )
    require(path.read_bytes() == gds, "source mutation")
    result.update(
        gds=digest(gds),
        runner=RUNNER,
        main_deck=MAIN,
        tool=TOOL,
        revision=REV,
        design=label,
        run=source_run,
        runner_exit=proc.returncode,
        decision="HOLD",
        physical=False,
        authorized=False,
        markers_present=violated,
        checks=["main", "antenna", "density", "sg13cmos5l_maximal"],
        protocol=digest((HERE / "drc-plan.md").read_bytes()),
    )
    if diagnostic:
        result["diagnostic_only"] = True
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdk", type=Path, default=Path("build/ihp"))
    p.add_argument("--design", choices=("all", *MODELS), default="sv1")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    pdk = a.pdk.resolve()
    require(
        subprocess.check_output(
            ["git", "-C", pdk, "rev-parse", "HEAD"], text=True
        ).strip()
        == REV,
        "unexpected PDK",
    )
    subprocess.run(["git", "-C", pdk, "diff", "--exit-code", "HEAD"], check=True)
    require(
        subprocess.check_output(["klayout", "-b", "-v"], text=True).strip()
        == "KLayout " + TOOL,
        "version",
    )
    receipts = OUT / "records"
    receipts.mkdir(parents=True, exist_ok=True)
    incomplete = []
    for label in MODELS if a.design == "all" else (a.design,):
        try:
            result = record(label, pdk, a.fetch)
        except (ValueError, subprocess.SubprocessError) as problem:
            incomplete.append(label)
            print("NO RESULT", label, str(problem), flush=True)
            continue
        filename = label + ".json"
        raw = formatted(result)
        print(
            label,
            "categories",
            result["category_instances"],
            "markers",
            result["markers"],
            "review",
            digest(raw),
            flush=True,
        )
        print("By cell", json.dumps(result["violations"], sort_keys=True)[:1800])
        (receipts / filename).write_bytes(raw)
        if a.check:
            require(
                (HERE / "drc" / filename).read_bytes() == raw, "review result changed"
            )
    require(not incomplete, "incomplete checks " + str(incomplete))
    print("Audit completed. Inspect marker counts. All designs remain HOLD.")


if __name__ == "__main__":
    main()
