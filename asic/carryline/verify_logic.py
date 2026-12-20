"""Check every proof receipt, including the local counterexample expectations."""

import argparse
import json

from asic.recurrence import archives

from . import delivery, proof, screen, stage
from .stage import digest, require

PREFIX = "audit/carryline-reports/"
ARCHIVE = "7b62a37844a7098b19f3e542a60403e8013b21b1"
JOB = "feedback-carry-logic"
RUN = "50569848995"
REV = "2f475399e119d3356e7b6107c7d32de7a38ba5e6"
ROOT = delivery.RECORDS / "logic"


def claims(result, mode, net, topology=None):
    require(
        result["schema"] == "sv-carry-relation-1"
        and result["physical"] is result["approved"] is False
        and result["net"] == net
        and result["mode"] == mode
        and result["registers"] == 334
        and result["outputs"] == 24
        and result["free"] == 353
        and result["nodes"] > 353
        and set(result["mutants"])
        == {"operand", "inactive_lane", "tap", "carry", "clock", "status", "stale"}
        and all(0 <= int(v, 16) < 2**353 for v in result["mutants"].values()),
        "wrong correspondence certificate",
    )
    body = result["topology"]
    require(
        len(set(body["state"])) == 334
        and body["source"] == body["state"][288]
        and body["ordered_cells"] == [f"delay_{j:03d}" for j in range(1, 126)]
        and body["fork"] == "carry_branch"
        and (body == topology if topology is not None else body["repair_delays"] == 0),
        "different clock or data topology",
    )


def inspect(mode, report, area, raw=False, fetch=False):
    require(
        report["schema"] == "sv-carryline-logic-1"
        and report["mode"] == mode
        and report["physical"] is report["approved"] is False
        and report["projects"] == delivery.LOCK,
        "logic scope",
    )
    source = digest(stage.rtl(mode).encode())
    rows = [
        ("src/project.v", "alias", True, source),
        ("src/project.v", "cells", False, source),
    ]
    if mode in delivery.FAILURES:
        info = report["mapped"]
        require(
            info["layout"] == area["layouts"][mode] and report["routed"] is None,
            "changed map",
        )
        net = info["layout"]["net"]
        claims(info["state"], mode, net)
        rows.append(("mapped.v", "mapped", False, net))
    else:
        base = "carryflip" if "flip" in mode else "carryline"
        require(
            report["mapped"] == {"same_source": base}
            and source == area["layouts"][base]["source"],
            "layout provenance",
        )
        doc = json.loads((delivery.RECORDS / (mode + ".json")).read_bytes())
        claims(report["routed"], mode, doc["net_sha256"], doc["registers"])
        if raw or fetch:
            _, body, *_ = delivery.read(mode, fetch)
            require(
                proof.prove(body.decode(), mode) == report["routed"],
                "different routed state proof",
            )
        rows.append(("routed.v", "routed", False, doc["net_sha256"]))
    require(
        report["simulations"]
        == [
            {
                "file": n,
                "kind": k,
                "functional_alias": f,
                "source": sha,
                "result": stage.SIGNATURE,
            }
            for n, k, f, sha in rows
        ],
        "wrong simulation input or result",
    )
    return len(rows)


def check(record=False, raw=False, fetch=False):
    require(digest(stage.manifest()) == delivery.LOCK, "source version")
    if raw or fetch:
        from characterization.library import verify

        verify(fetch)
    names = ["area.json"] + [m + "-logic.json" for m in stage.MODES]
    if record:
        receipt, body = archives.seal(RUN, ARCHIVE, JOB)
        reports = {k: json.loads(body[PREFIX + k]) for k in names}
    else:
        reports, receipt = archives.read(JOB, names, prefix=PREFIX, root=ROOT)
        if raw or fetch:
            archives.raw(receipt, JOB, fetch)
    require(
        receipt["pin"]["commit"] == ARCHIVE
        and receipt["pin"]["run"] == RUN
        and receipt["manifest"]["head_sha"] == REV
        and set(receipt["manifest"]["files"]) == {PREFIX + n for n in names},
        "archive identity",
    )
    area = reports["area.json"]
    local = json.loads(screen.PATH.read_bytes())
    require(
        screen.validate(area) == screen.validate(local) == "1x2"
        and area["liberty"] == local["liberty"],
        "host-dependent decision",
    )
    counts = sum(
        inspect(m, reports[m + "-logic.json"], area, raw, fetch) for m in stage.MODES
    )
    require(counts == 12, "incomplete simulations")
    if record:
        archives.retain(receipt, JOB, body, names, prefix=PREFIX, root=ROOT)
    for mode, study in area["layouts"].items():
        print(
            mode,
            "reported areas",
            local["layouts"][mode]["area_um2"],
            study["area_um2"],
            "same mapped bytes",
            study["net"] == local["layouts"][mode]["net"],
        )
    print(
        counts, "scoreboards, 4 transition proofs, 28 rejected controls. No hardware."
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    options = cli.add_mutually_exclusive_group()
    options.add_argument("--raw", action="store_true")
    options.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    options.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    check(args.record, args.raw, args.fetch)
