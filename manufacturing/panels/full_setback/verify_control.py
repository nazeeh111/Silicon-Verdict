"""Verify the process result on the failing third-series geometry."""

import argparse
import gzip
import json
from itertools import product

from asic.recurrence import archives
from characterization.shuttle27 import process, technology
from manufacturing import dsp_pex
from manufacturing.panels import extract
from manufacturing.records import TOP, digest, formatted, require

from ..tile_edge import geometry, transfer
from . import control, series
from . import inputs as I

CACHED = series.HOME / "control"
SOURCE = "bac82da1047b0ac02c9f10019c2119f2eb4eaf52"
RECEIPT = "be37a7ce4883c2831de71df66d203deea166ea2e0a13b10be54d107fa2a10886"
PIN = "977fa329fa89a2117eea885cb5192ba8d1fa5ba2be756969032a6aaf48c1620b"


def load():
    raw = (CACHED / "receipt.json").read_bytes()
    require(digest(raw) == RECEIPT, "different process run")
    receipt = json.loads(raw)
    m = archives.check(receipt, transfer.JOB)
    require(
        m["head_sha"] == SOURCE
        and digest(formatted(m)) == PIN == receipt["pin"]["manifest_sha256"],
        "wrong process source",
    )
    files = m["files"]
    prefix = transfer.PREFIX
    table = (CACHED / "geometry.json").read_bytes()
    body = gzip.decompress((CACHED / "comparison.json.gz").read_bytes())
    doc = json.loads(body)
    names = {
        "geometry.json",
        "comparison.json",
        "filler-checks.json",
        "bare-checks.json",
        "bare.json",
        "drawing.json",
        "filler.json",
    }
    require(
        set(files) == {prefix + k for k in names}
        and digest(table) == files[prefix + "geometry.json"] == doc["layout_check"]
        and digest(body) == files[prefix + "comparison.json"]
        and all(
            digest(formatted(doc["layouts"][k])) == files[prefix + k + "-checks.json"]
            for k in process.KINDS
        ),
        "different outcome or inputs",
    )
    return doc, json.loads(table), receipt


def validate(doc, geo):
    target = control.decision()
    streams = target["streams"]
    require(
        doc["schema"] == "sv-patch-control-1"
        and doc["publication"] == control.PUBLISHED
        and doc["selection"] == control.PIN
        and doc["plan"] == I.PLAN
        and doc["design"] == control.DESIGN
        and doc["decision"] == "HOLD"
        and doc["physical"] is doc["integrated"] is doc["approved"] is False
        and doc["streams"] == streams
        and (doc["source_pdk"], doc["checked_pdk"]) == technology.REVISIONS
        and doc["technology"] == technology.PIN,
        "control identity",
    )
    area = geo["areas_nm2"]
    total = target["status"]["coverage_nm2"]
    require(
        area
        == {
            "bare": {"0": I.AREA, "22": 0},
            "filler": {"0": I.AREA, "22": total - I.AREA},
            "drawing": {"0": total, "22": 0},
        }
        and I.TARGET - total == 10284240,
        "layer or area",
    )
    gap = geo["neighbors"]
    census = {a + "/" + b: 0 for a, b in product(geometry.CASES, repeat=2)}
    require(
        set(geo["streams"]) == set(geometry.CASES)
        and geo["streams"][geometry.SPECIAL]["stream"] == streams["filler"]
        and min(v["edge_nm"] for v in geo["streams"].values()) == 420
        and gap["orientations"] == 1152
        and gap["failed_by_pair"] == census
        and gap["failures"] == gap["violating_gaps"] == gap["largest_move_nm"] == 0
        and not gap["witnesses"],
        "neighbor result",
    )
    require(
        set(doc["layouts"]) == set(process.KINDS)
        and set(doc["networks"]) == set(streams),
        "missing process branch",
    )
    devices = {
        "sg13_lv_nmos": 7500,
        "sg13_lv_pmos": 7500,
        "dantenna": 1,
        "dpantenna": 1,
    }
    for name, v in doc["layouts"].items():
        report = v["drc"]
        expected = ["M2.j"] if name == "filler" else ["M2.j", "M3.j", "M4.j", "TM1.c"]
        match = {k: r["match"] for k, r in v["devices"].items()}
        require(
            report["gds"] == v["inventory"]["gds_sha256"] == streams[name]
            and v["inventory"]["devices_with_multiplicity"] == devices
            and v["inventory"]["revision"] == technology.REVISIONS[1]
            and report["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"]
            and report["violations"] == {k: {TOP: 1} for k in expected}
            and report["markers"] == len(expected)
            and report["markers_present"] is True
            and report["runner_exit"] == 1,
            "DRC or devices",
        )
        require(
            match == {"reference": True, "flipflop": False, "width": False}
            and all(type(x) is bool for x in match.values())
            and match == doc["comparison"]["layout"][name]["matches"],
            "LVS controls",
        )
    for name, count in (("bare", 233013), ("filler", 229647), ("drawing", 332658)):
        obs = doc["networks"][name]
        cmp = doc["comparison"]["network"][name]
        require(
            obs["gds"] == streams[name]
            and obs["capacitors"]
            == obs["elements"]["C"]
            == sum(obs["signs"].values())
            == count
            and cmp["capacitors"] == count
            and cmp["identical_spice_text"] is (name == "bare"),
            "capacitor count or control",
        )


def run(raw=False, fetch=False):
    require(not fetch or raw, "use --raw with --fetch")
    doc, geo, receipt = load()
    validate(doc, geo)
    if raw:
        files = archives.raw(receipt, transfer.JOB, fetch)
        header, _, _, prior, check, *_ = control.setup(fetch)
        require(
            all(doc[k] == v for k, v in header.items())
            and process.analyze(doc, prior) == doc["comparison"]
            and all(geo[k] == v for k, v in check.items()),
            "fresh process inputs",
        )
        values = {
            k: extract.read_text(files[transfer.PREFIX + k + ".json"], v)
            for k, v in doc["networks"].items()
        }
        require(
            dsp_pex.scores(values) == doc["spelling"]
            and extract.quantify(values) == doc["numeric"],
            "numeric replay",
        )
    print(
        "Metal2",
        I.TARGET - control.decision()["status"]["coverage_nm2"],
        "nm2 short. Matched 1152 neighbor records.",
    )
    for k, v in doc["layouts"].items():
        print(k, v["drc"]["violations"], doc["comparison"]["layout"][k]["matches"])
    for k, v in doc["networks"].items():
        print(k, v["capacitors"], doc["numeric"][k]["sum_fF"], "fF listed")
    print("HOLD")
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    run(**vars(cli.parse_args()))
