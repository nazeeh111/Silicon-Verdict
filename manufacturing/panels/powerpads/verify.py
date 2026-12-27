"""Read the pinned process run, recount every network and check the scope of the result."""

import argparse
import gzip
import json
from decimal import Decimal
from itertools import product
from pathlib import Path

from asic.recurrence import archives
from characterization.shuttle27 import technology
from manufacturing import dsp_pex
from manufacturing.panels import extract
from manufacturing.panels.full_setback import verify_control
from manufacturing.panels.tile_edge import geometry, transfer
from manufacturing.records import TOP, digest, formatted, require, tree

from . import arrays, carrier, export, overlay

DATA = arrays.HERE / "records"
PIN = {
    "run": "52089470602",
    "commit": "ea8c9ec7b5e00b1a7c4e2006f4daf984089b2ab5",
    "manifest_sha256": "1545495d81c2f7bbba0b816ab28758bc98a5ee9a2cf4ab13b6b8f3d74ec21dda",
}
PROGRAM = "714a999955ff4e4ce4f64a5a8c1c095a573723b9"
SIZES = {"bare": 233013, "expanded": 233003, "filler": 229635, "drawing": 332606}


def scope(receipt):
    m = archives.check(receipt, transfer.JOB)
    require(
        receipt["pin"] == PIN
        and digest(formatted(m)) == PIN["manifest_sha256"]
        and m["head_sha"] == PROGRAM,
        "process provenance",
    )
    names = {"geometry.json", "comparison.json"}
    names.update(k + ".json" for k in carrier.EXTRACT)
    names.update(k + "-checks.json" for k in carrier.VARIANTS)
    require(
        set(m["files"]) == {transfer.PREFIX + name for name in names},
        "incomplete process archive",
    )
    return {k.removeprefix(transfer.PREFIX): v for k, v in m["files"].items()}


def read():
    receipt = json.loads((DATA / "receipt.json").read_bytes())
    files = scope(receipt)
    geometry_raw = (DATA / "geometry.json").read_bytes()
    body = gzip.decompress((DATA / "comparison.json.gz").read_bytes())
    report = json.loads(body)
    require(
        digest(geometry_raw) == files["geometry.json"] == report["layout_check"]
        and digest(body) == files["comparison.json"]
        and body == formatted(report)
        and all(
            digest(formatted(row)) == files[name + "-checks.json"]
            for name, row in report["layouts"].items()
        ),
        "changed local evidence",
    )
    return report, json.loads(geometry_raw), receipt


def validate(report, check):
    spec = json.loads(overlay.RECORD.read_bytes())
    require(
        digest(overlay.RECORD.read_bytes()) == carrier.SELECTION
        and report["publication"] == carrier.COMMIT
        and report["schema"] == "sv-powerpads-process-1"
        and report["plan"] == arrays.PLAN
        and report["selection"] == carrier.SELECTION
        and report["design"] == carrier.PADS
        and report["approved"] is report["physical"] is report["integrated"] is False
        and report["decision"] == "HOLD"
        and report["top"] == TOP
        and report["streams"] == spec["geometry"]["digests"]
        and (report["source_pdk"], report["checked_pdk"]) == technology.REVISIONS
        and report["technology"] == technology.PIN,
        "source or decision mismatch",
    )
    a, b, c = spec["checks"]["union_nm2"]
    require(
        check["areas_nm2"]
        == {
            "bare": {"0": a, "22": 0},
            "expanded": {"0": b, "22": 0},
            "filler": {"0": b, "22": c - b},
            "drawing": {"0": c, "22": 0},
        }
        and 100 * c >= 35 * 202080 * 154980
        and b - a == spec["selection"]["gain_nm2"],
        "power landing areas",
    )
    n = check["neighbors"]
    require(
        n["orientations"] == 1152
        and n["failures"] == n["violating_gaps"] == n["largest_move_nm"] == 0
        and not n["witnesses"]
        and n["failed_by_pair"]
        == {x + "/" + y: 0 for x, y in product(geometry.CASES, repeat=2)}
        and set(check["streams"]) == set(geometry.CASES)
        and min(v["edge_nm"] for v in check["streams"].values()) == 420
        and check["streams"][geometry.SPECIAL]["stream"] == report["streams"]["filler"],
        "neighbor or inset failure",
    )
    require(
        set(report["layouts"]) == set(carrier.VARIANTS)
        and set(report["networks"]) == set(carrier.EXTRACT) == set(report["numeric"]),
        "missing layout or network",
    )
    old, prior, _ = verify_control.load()
    verify_control.validate(old, prior)
    require(
        report["layouts"]["bare"] == old["layouts"]["bare"]
        and all(
            old[k] == report[k]
            for k in (
                "magic",
                "klayout",
                "netlists",
                "original_device_manifest",
                "cdl",
                "spice",
                "probe",
                "technology_scripts",
                "lvs_deck",
            )
        ),
        "original layout reference",
    )
    for variant, observation in report["layouts"].items():
        drc = observation["drc"]
        hits = (
            {k: {TOP: 1} for k in ("M2.j", "M3.j", "M4.j", "TM1.c")}
            if variant != "filler"
            else {}
        )
        require(
            drc["gds"]
            == report["streams"][variant]
            == observation["inventory"]["gds_sha256"]
            and observation["inventory"]["revision"] == technology.REVISIONS[1]
            and observation["inventory"]["devices_with_multiplicity"]
            == {
                "sg13_lv_nmos": 7500,
                "sg13_lv_pmos": 7500,
                "dantenna": 1,
                "dpantenna": 1,
            }
            and drc["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"]
            and drc["violations"] == hits
            and drc["markers"] == len(hits)
            and drc["markers_present"] is bool(hits)
            and drc["runner_exit"] == int(bool(hits)),
            "device count or rule check failed",
        )
        tested = {k: v["match"] for k, v in observation["devices"].items()}
        require(
            all(type(x) is bool for x in tested.values())
            and tested == {"reference": True, "flipflop": False, "width": False}
            and all(
                v["layout_devices_before_simplification"] > 0
                for v in observation["devices"].values()
            ),
            "LVS controls",
        )
    for k, row in report["networks"].items():
        require(
            row["gds"] == report["streams"][k]
            and row["capacitors"]
            == row["elements"]["C"]
            == sum(row["signs"].values())
            == SIZES[k],
            "incomplete capacitor list",
        )
    reference = old["networks"]["bare"]
    now = report["networks"]["bare"]
    changes = sorted(
        k for k in reference.keys() | now.keys() if reference.get(k) != now.get(k)
    )
    require(
        changes == ["ext_counts", "extraction_sha256"]
        and reference["ext_counts"] == {**now["ext_counts"], "cap": 643927}
        and now["ext_counts"]["cap"] == 643922
        and old["numeric"]["bare"] == report["numeric"]["bare"],
        "incorrect repeat comparison",
    )
    delta = Decimal(report["numeric"]["filler"]["sum_fF"]) - Decimal(
        old["numeric"]["filler"]["sum_fF"]
    )
    return {
        "unmodified_extraction_prediction": "failed",
        "different_fields": changes,
        "same_bare_spice": now["text_sha256"] == reference["text_sha256"],
        "fixed_fill_delta_fF": str(delta),
        "decision": "HOLD",
    }


def recount(files, report):
    obs = {
        k: extract.read_text(files[transfer.PREFIX + k + ".json"], entry)
        for k, entry in report["networks"].items()
    }
    require(
        extract.quantify(obs) == report["numeric"]
        and dsp_pex.scores(obs) == report["spelling"],
        "network multiplicities or spellings",
    )
    return sum(v["capacitors"] for v in report["networks"].values())


def record(fetch):
    if fetch:
        tree(PIN["commit"], True)
    receipt, files = archives.seal(PIN["run"], PIN["commit"], transfer.JOB)
    scope(receipt)
    compact = {
        "receipt.json": formatted(receipt),
        "geometry.json": files[transfer.PREFIX + "geometry.json"],
        "comparison.json.gz": gzip.compress(
            files[transfer.PREFIX + "comparison.json"], mtime=0
        ),
    }
    proof = validate(
        json.loads(files[transfer.PREFIX + "comparison.json"]),
        json.loads(compact["geometry.json"]),
    )
    print(proof, flush=True)
    DATA.mkdir(exist_ok=True)
    require(
        not any((DATA / name).exists() for name in compact), "existing local receipt"
    )
    for name, data in compact.items():
        with (DATA / name).open("xb") as out:
            out.write(data)
    read()


def run(raw=False, fetch=False, folder=None):
    if folder is not None:
        require(raw and not folder.exists(), "supply --raw and a new export path")
    report, geometry_result, receipt = read()
    result = validate(report, geometry_result)
    if raw:
        files = archives.raw(receipt, transfer.JOB, fetch)
        print("Decoded", recount(files, report), "capacitors", flush=True)
        header, _, gds, prior, check, _, _, doc = carrier.setup(fetch)
        require(
            all(report[k] == v for k, v in header.items())
            and carrier.compare(report, prior) == report["comparison"]
            and all(geometry_result[k] == v for k, v in check.items()),
            "rebuilt layouts do not match",
        )
        if folder is not None:
            print("Exported", export.emit(folder, doc, gds), flush=True)
    print(result, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--export", type=Path, metavar="NEW_DIRECTORY")
    args = parser.parse_args()
    require(not args.fetch or args.raw or args.record, "use --raw for downloads")
    if args.record:
        record(args.fetch)
    run(args.raw, args.fetch and not args.record, args.export)
