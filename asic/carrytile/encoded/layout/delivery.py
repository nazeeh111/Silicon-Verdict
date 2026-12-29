"""Verify a compact selection from the public main jobs with no network or extraction."""

import io
import json
import lzma
import re
import tarfile
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as XML

from asic.carryjoint.placement import locate
from manufacturing import records
from manufacturing.records import digest, formatted, require

from ... import proof
from ...bypass.design import write
from ...density78.placement import read as placement
from .. import mapped_proof
from . import forecast, stage, wires

BASE = stage.HERE / "records"
FREEZE = "1b1aaf870c92e76d649e983bea86c32f37c25acc"
PROJECTS = "c77d78774739f35e937f099fa32d73d13d4e4daf3a9be60a7a3535bb6319af7d"
REPO = "nazeeh111/Silicon-Verdict"
ROOT_URL = f"https://github.com/{REPO}/actions/runs/"
TOP = stage.TOP
LIMIT = 24 * 1024 * 1024
CORNERS = {"ff": "fast_1p32V_m40C", "tt": "typ_1p20V_25C", "ss": "slow_1p08V_125C"}
LVS = "reports/66-netgen-lvs/reports/lvs.netgen.rpt"
DEF = f"final/def/{TOP}.def"
SDC = f"final/sdc/{TOP}.sdc"
NET = f"submission/{TOP}.v"
SPEF = f"submission/{TOP}.nom.spef"
GDS = f"submission/{TOP}.gds"
METRICS = "final/metrics.json"
SOURCE = ("src/project.v", "src/config.json", "docs/info.md", "info.yaml", "LICENSE")
SUBMISSION = (
    "commit_id.json",
    "pdk.json",
    "resolved.json",
    "stats/metrics.csv",
    "stats/synthesis-stats.txt",
    *(TOP + ext for ext in (".v", ".gds", ".lef", ".nom.spef", ".oas")),
)
REPORTS = (
    DEF,
    SDC,
    METRICS,
    "final/spice/" + TOP + ".spice",
    "final/pnl/" + TOP + ".pnl.v",
    *(f"final/sdf/nom_{corner}/{TOP}__nom_{corner}.sdf" for corner in CORNERS.values()),
)
CHECKS = tuple(
    f"reports/55-openroad-stapostpnr/nom_{c}/checks.rpt" for c in CORNERS.values()
)
PRECHECK = (
    "results.xml",
    "drc_pin_label.xml",
    "drc_sg13cmos5l.xml",
    "drc_zero_area.xml",
)
EXPECTED_TOOLS = {
    "FLOW_NAME": "LibreLane",
    "FLOW_VERSION": "3.1.0rc1",
    "PDK": "ihp-sg13cmos5l",
    "PDK_VERSION": records.REV,
    "PDK_SOURCE": "IHP-Open-PDK",
}


def inventory():
    return {
        *SOURCE,
        *("submission/" + k for k in SUBMISSION),
        LVS,
        *CHECKS,
        *REPORTS,
        *("precheck/" + k for k in PRECHECK),
        "gatelevel/results.xml",
        "placement.txt",
    }


def archive(files):
    require(files.keys() == inventory(), "archive selection")
    image = io.BytesIO()
    with tarfile.open(mode="w", fileobj=image, format=tarfile.USTAR_FORMAT) as tar:
        for name, raw in sorted(files.items()):
            entry = tarfile.TarInfo(name)
            entry.mode = 0o644
            entry.size = len(raw)
            tar.addfile(entry, io.BytesIO(raw))
    data = image.getvalue()
    require(len(data) <= LIMIT, "archive byte budget")
    return lzma.compress(data, format=lzma.FORMAT_XZ, preset=3)


def recover(blob):
    require(0 < len(blob) < LIMIT, "invalid packet length")
    dec = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=64 << 20)
    raw = dec.decompress(blob, max_length=LIMIT + 1)
    require(
        len(raw) <= LIMIT and dec.eof and not dec.unused_data,
        "trailing or excessive XZ",
    )
    expected = inventory()
    files = {}
    with tarfile.open(mode="r:", fileobj=io.BytesIO(raw)) as tar:
        for item in tar:
            require(
                item.isfile()
                and item.name in expected
                and item.name not in files
                and item.mode == 0o644
                and 0 < item.size <= 4_000_000
                and not item.pax_headers,
                "unrecognized delivery member",
            )
            files[item.name] = tar.extractfile(item).read()
    require(files.keys() == expected, "missing delivery files")
    return files


def audit_sources(mode, files):
    expected = stage.files(mode)
    require(
        all(expected[k] == files[k] for k in SOURCE),
        "wrong source, configuration, pin contract or mode",
    )
    require(digest(stage.LOCK.read_bytes()) == PROJECTS, "registration digest")
    spec = json.loads(stage.LOCK.read_bytes())
    require(
        spec["inputs"][mode]["files"] == {k: digest(v) for k, v in expected.items()},
        "unregistered test or source",
    )
    require(
        forecast.recorded()["physical"] is False
        and spec["forecast"] == digest(forecast.OUT.read_bytes()),
        "forecast",
    )
    return spec["inputs"][mode]


def physical_checks(mode, files, meta, freeze):
    """Verify a single-tile package with the F controller and test contract."""
    require(set(files) == inventory(), "delivery inventory")
    require(
        meta["branch"] == "main"
        and meta["freeze"] == freeze
        and meta["repository"] == REPO
        and meta["mode"] == mode
        and re.fullmatch("[0-9a-f]{40}", meta["sha"])
        and type(meta["run"]) is int
        and meta["run"] > 0
        and meta["attempt"] == 1
        and meta["workflow"] == ".github/workflows/recurrence.yaml",
        "run identity",
    )
    require(
        set(meta["jobs"]) == {"gds", "gl_test", "precheck"}
        and all(type(j) is int and j > 0 for j in meta["jobs"].values())
        and len(set(meta["jobs"].values())) == 3,
        "job inventory",
    )
    require(
        set(meta["artifacts"])
        == {"GDS_logs", "tt_submission", "gatelevel_test_results", "precheck_reports"}
        and all(
            re.fullmatch("[0-9a-f]{64}", a["sha256"])
            and type(a["id"]) is int
            and 0 < a["size"] < 64 * 1024 * 1024
            for a in meta["artifacts"].values()
        ),
        "artifacts",
    )
    original = {"head_sha": meta["sha"], "html_url": ROOT_URL + str(meta["run"])}
    decision = records.check(
        original, files, gate_count=stage.CHECKS, gate_trials=stage.CASES
    )
    require(
        decision["process"] == EXPECTED_TOOLS
        and abs(decision["area_um2"] - 202.08 * 154.98) < 0.5,
        "process or outline",
    )
    report = XML.fromstring(files["gatelevel/results.xml"])
    require(
        len(list(report.iter("testcase"))) == 1
        and not any(
            report.findall(".//" + key) for key in ("failure", "error", "skipped")
        )
        and sum(
            (line.text or "").splitlines().count(stage.SIGNATURE)
            for line in report.iter("system-out")
        )
        == 1,
        "gate test",
    )
    require(
        len(list(XML.fromstring(files["precheck/results.xml"]).iter("testcase"))) == 10,
        "precheck duplicates",
    )
    sd = files[SDC]
    require(
        sd.count(b"create_clock ") == 1
        and b"-period 125.0000" in sd
        and b"set_clock_uncertainty 0.2500" in sd
        and b"set_max_fanout 10.0000" in sd,
        "clock control",
    )
    metrics = json.loads(files[METRICS])
    sdf = {}
    for key, corner in CORNERS.items():
        data = files[f"final/sdf/nom_{corner}/{TOP}__nom_{corner}.sdf"]
        checks = files[f"reports/55-openroad-stapostpnr/nom_{corner}/checks.rpt"]
        require(b"VIOLATED" not in checks, "timing exception " + corner)
        counts = [
            data.count(pattern)
            for pattern in (b"(INTERCONNECT ", b"(IOPATH ", b"(SETUP ")
        ]
        counts.append(
            data.count(b"(WIDTH (posedge CLK") + data.count(b"(WIDTH (negedge CLK")
        )
        require(counts[2:] == [284, 284] and min(counts[:2]) > 0, "SDF coverage")
        sdf[key] = counts
    require(len(set(map(tuple, sdf.values()))) == 1, "SDF inventory drift")
    density = placement(files["placement.txt"].decode())
    d = Decimal(density["minimum"])
    require(
        Decimal(density["requested"]) == Decimal("0.82")
        and 0 < d <= Decimal(density["initial"]) <= 1
        and density["warning"] is (d > Decimal("0.82"))
        and all(0 < Decimal(v) <= 1 for v in density["adjustments"]),
        "placement log",
    )
    return decision, sdf, density, metrics


def receipt(mode, files, meta, *, prove=True):
    base, width = stage.split(mode)
    spec = audit_sources(mode, files)
    decision, sdf, density, metrics = physical_checks(mode, files, meta, FREEZE)
    net = files[NET]
    require(digest(net) != spec["pre_route_network"], "wrong netlist stage")
    logical = wires.logical(net, width)
    graph = proof.Network(logical.decode("ascii"))
    topology = graph.structure()
    points = locate(files[DEF], net, topology, spec["methods"])
    decision.update(
        {
            "schema": "sv-f-route-1",
            "evidence": "isolated_macro",
            "physical": False,
            "approved": False,
            "decision": "HOLD",
            "qualified_for_hardware": False,
            "run_data": meta,
            "files": {k: digest(raw) for k, raw in files.items()},
            "placement": density,
            "locations": points,
            "registers": topology,
            "methods": spec["methods"],
            "sdf_counts": sdf,
            "clock_ps": 125000,
            "uncertainty_ps": 250,
            "checks": stage.SIGNATURE,
            "counts": {
                k: v
                for k, v in metrics.items()
                if k
                in (
                    "design__instance__count__stdcell",
                    "design__instance__area__stdcell",
                    "design__instance__utilization",
                    "design__instance__count",
                    "design__instance__area",
                )
            },
        }
    )
    if prove:
        decision["proof"] = mapped_proof.check_one(logical, base, width)
        require(
            decision["proof"]["topology_sha256"] == digest(formatted(topology))
            and len(decision["proof"]["counterexamples"]) == 10,
            "routed logic proof",
        )
    return decision


def package(mode, folder=BASE, *, prove=False):
    stage.split(mode)
    path = folder / mode
    blob = (path / "delivery.tar.xz").read_bytes()
    report = (path / "delivery.json").read_bytes()
    doc = json.loads(report)
    require(
        digest(blob) == doc["archive_sha256"] and formatted(doc) == report,
        "archive binding",
    )
    files = recover(blob)
    got = receipt(mode, files, doc["run_data"], prove=prove)
    if not prove:
        got["proof"] = doc["proof"]
    got["archive_sha256"] = digest(blob)
    require(formatted(got) == report, "receipt mismatch")
    return doc, files[NET], files[SDC], files[SPEF]


def save(mode, meta, files, output):
    report = receipt(mode, files, meta)
    blob = archive(files)
    require(recover(blob) == files, "packet round trip")
    report["archive_sha256"] = digest(blob)
    write(output / mode, {"delivery.tar.xz": blob, "delivery.json": formatted(report)})
    require(package(mode, output)[0] == report, "saved bytes differ")


def verify(folder=BASE, *, prove=False):
    for mode in stage.MODES:
        doc = package(mode, folder, prove=prove)[0]
        print(
            mode,
            doc["run_data"]["run"],
            doc["setup_slack_ns"],
            doc["hold_slack_ns"],
            doc["gds_sha256"],
            len(doc["prechecks"]),
            doc["decision"],
            flush=True,
        )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--prove",
        action="store_true",
        help="repeat the Boolean proofs with the pinned library",
    )
    parser.add_argument("--folder", type=Path, default=BASE)
    args = parser.parse_args()
    verify(args.folder, prove=args.prove)
