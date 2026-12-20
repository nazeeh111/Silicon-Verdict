"""Check every proof receipt, including the local counterexample expectations."""

import argparse
import json

from asic.recurrence import archives

from . import delivery, logic, proof, stage
from .stage import digest, require

PREFIX = "audit/offset-reports/"
ARCHIVE = "54801a399bb8f80155be3e838f7542121ea74d57"
JOB = "feedback-offset-logic"
RUN = "50557600263"
REV = "eb5e957d5a74d6ca71947a4be43b3b466d7fd5c5"
ROOT = delivery.RECORDS / "logic"
LIB = "34163f3e7de9f854afac57332ba06f1739b78e7ac35660a8a5ddd39c570124ad"


def claims(result, mode, expected):
    positive = {f"sv_{x}": "proved" for x in proof.GOOD}
    negative = {f"bad_{x}": "counterexample" for x in proof.BAD}
    require(
        result["schema"] == "sv-offset-relation-1"
        and result["physical"] is result["approved"] is False
        and result["layout"] == mode
        and result["verilog"] == expected
        and result["claims"] == {**positive, **negative}
        and len(positive) == 11
        and len(negative) == 6
        and result["prior_bits"] == 124
        and result["liberty"] == LIB,
        "different or incomplete proof",
    )


def inspect(mode, report, raw=False, fetch=False):
    require(
        report["schema"] == "sv-offset-logic-1"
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
    if mode.endswith("wide"):
        require(
            report["mapped"] == {"same_source": mode[:-4]}
            and stage.rtl(mode) == stage.rtl(mode[:-4]),
            "unmatched mapping",
        )
    else:
        rec = report["mapped"]
        require(
            rec["script"] == digest(logic.MAP.encode())
            and rec["census"]["delays"] == 125
            and rec["census"]["hold_delay_cells"] == 0
            and rec["census"]["flops"] == 124,
            "wrong mapped structure",
        )
        index = rec["state"]["verilog"]
        claims(rec["state"], mode, index)
        rows.append(("mapped.v", "mapped", False, index))
    if mode in delivery.RUNS:
        doc = json.loads((delivery.RECORDS / (mode + ".json")).read_bytes())
        claims(report["routed"], mode, doc["net_sha256"])
        if raw or fetch:
            _, net, *_ = delivery.read(mode, fetch)
            require(
                digest(proof.harness(net.decode(), mode).encode())
                == report["routed"]["miter"],
                "miter drift",
            )
        rows.append(("routed.v", "routed", False, doc["net_sha256"]))
    else:
        require(report["routed"] is None, "failed layout received a proof")
    require(
        report["simulations"]
        == [
            {
                "file": name,
                "kind": kind,
                "functional_alias": alias,
                "source": pin,
                "result": stage.SIGNATURE,
            }
            for name, kind, alias, pin in rows
        ],
        "missing scoreboard",
    )
    return len(rows)


def check(record=False, raw=False, fetch=False):
    require(digest(stage.freeze()) == delivery.LOCK, "source version")
    names = [m + "-logic.json" for m in stage.MODES]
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
    counts = sum(
        inspect(m, reports[m + "-logic.json"], raw, fetch) for m in stage.MODES
    )
    require(counts == 13, "simulation coverage")
    if record:
        archives.retain(receipt, JOB, body, names, prefix=PREFIX, root=ROOT)
    print(
        "13 scoreboards, 55 state and output claims, 30 negative controls. No hardware."
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    options = cli.add_mutually_exclusive_group()
    options.add_argument("--raw", action="store_true")
    options.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    options.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    check(args.record, args.raw, args.fetch)
