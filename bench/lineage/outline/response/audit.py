"""Reassemble named evidence, authenticate every member and replay register comparisons."""

import argparse
import json
from itertools import product

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import compare, run
from . import inputs as p

BASE = p.HERE / "records"
PREFIX = "audit/openrcx/reports/"
STAGE = "outline-rcx"
RECORD = (
    "49475512063",
    "35bc1649b99ad889de4b263e8959dca8ec664736",
    "288b6a0fb6d6fb55afaa75db68a061e7b45512ac",
    "b62c650b315b5e8a96d3004f7ee1bd16023b62dcec1da9d75d1af923a3dcc005",
)
INPUT = "4fa807751bb294278187f4840af660184f31f711fb06cb566e32083b485e92c4"
SSCRIPT = "6085a144ecf8c98bb88ea044e4a5d06a66fd2e7bd7bad4b12c78301a0a4d1c44"
NAMES = ["summary.json", "process.json"]
SOURCES = {"bare", "filler", "repeat"}
ALL = (
    SOURCES
    | {"scaled", "summary", "process"}
    | {k + "-" + c for k, c in product(p.NAMES, p.VIEWS)}
)


def pin(meta, stage, identity, prefixes):
    m = archives.check(meta, stage)
    rid, commit, head, certificate = identity
    require(
        m["head_sha"] == head
        and meta["pin"]
        == {"run": rid, "commit": commit, "manifest_sha256": certificate}
        and digest(formatted(m)) == certificate
        and set(m["files"]) == {pre + key + ".json" for key in ALL for pre in prefixes},
        "different run, archive or tree",
    )


def validate(record, summary, tcl, plan):
    source = record["inputs"]
    require(
        digest(formatted(source)) == INPUT == summary["pin_sha256"]
        and record["tools"] == {"openroad": "lln-26.4.post5", "sta": "3.1.0"}
        and record["sta_sha256"] == digest(run.FLOW.read_bytes())
        and record["extract_sha256"] == digest(tcl)
        and source["image"] == p.IMAGE
        and source["rules"] == p.MODEL_HASH
        and summary["decision"] == "HOLD"
        and summary["plan"] == plan
        and summary["postfill_signoff"]
        is summary["physical"]
        is summary["approved"]
        is False,
        "wrong inputs or evidence class",
    )
    timing = {n + "/" + c for n, c in product(p.NAMES, p.VIEWS)}
    require(
        record["programs"].keys() == SOURCES | timing
        and all(
            k["finished"]
            and k["clock_count"] == ("REGISTER_CENSUS 400" if tag in timing else None)
            for tag, k in record["programs"].items()
        ),
        "partial execution",
    )
    require(
        summary["geometry"]["layer_counts"]
        == {p.LAYERS[k]: v for k, v in p.SIZES.items()}
        and summary["geometry"]["shape_count"] == 5974
        and summary["geometry"]["unchanged_nonfill"]
        == source["original_and_diagnostic"]["bare.def"],
        "unsupported fill",
    )
    require(
        summary["reports"].keys() == timing
        and all(z["timed_checks"] == 4800 for z in summary["comparisons"].values())
        and set(summary["comparisons"]) == set(p.NAMES)
        and summary["comparisons"]["scaled"]["different_slacks"] > 0,
        "no control response",
    )
    for key in timing:
        group = summary["reports"][key]
        require(
            group["endpoints"].keys() == set(compare.PATHS)
            and group["diagnostic_sha256"].keys() == set(compare.TEXT),
            "wrong clock report",
        )
    return summary["electrical"]["same_as_bare_except_date"]


def rebuild(archive, prefix, inputs, plan):
    def load(name):
        return run.unpack(json.loads(archive[prefix + name + ".json"]))

    setup, physical = inputs
    graphics = {}
    circuits = {"archive": setup["archive.spef"]}
    for key in SOURCES:
        table = load(key)
        require(set(table) == {"db.def", "network.spef"}, "response pair")
        graphics[key] = table["db.def"]
        circuits[key] = table["network.spef"]
    circuits["scaled"] = load("scaled")["network.spef"]
    timings = {n + "/" + v: load(n + "-" + v) for n, v in product(p.NAMES, p.VIEWS)}
    result = compare.process(
        setup["chip.v"], graphics, circuits, timings, digest(formatted(physical))
    )
    result["plan"] = plan
    require(
        formatted(result) == archive[prefix + "summary.json"],
        "reconstructed timing drift",
    )
    return result


def replay(raw=False, fetch=False, write=False):
    files = None
    if write:
        require(raw or fetch, "raw archive required")
        meta, files = archives.seal(*RECORD[:2], STAGE)
        pin(meta, STAGE, RECORD, [PREFIX])
        archives.retain(meta, STAGE, files, NAMES, prefix=PREFIX, root=BASE / "initial")
    data, meta = archives.read(STAGE, NAMES, prefix=PREFIX, root=BASE / "initial")
    pin(meta, STAGE, RECORD, [PREFIX])
    summary = data["summary.json"]
    require(digest(formatted(summary)) == SSCRIPT, "wrong summary")
    equality = validate(data["process.json"], summary, run.EXTRACT.read_bytes(), p.PLAN)
    if raw or fetch:
        if files is None:
            files = archives.raw(meta, STAGE, fetch)
        system = p.material(fetch)
        require(data["process.json"]["inputs"] == system[1], "frozen inputs")
        rebuild(files, PREFIX, system, p.PLAN)
    print(
        "Compared",
        len(summary["reports"]) * 1600,
        "endpoint checks. Timestamp-normalized SPEF equality",
        equality,
    )
    print("HOLD. No physical validation.")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("raw", "fetch", "write"):
        parser.add_argument("--" + flag, action="store_true")
    replay(**vars(parser.parse_args()))
