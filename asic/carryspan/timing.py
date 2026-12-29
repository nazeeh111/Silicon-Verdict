"""Extract signed carry paths from the smaller isolated layouts.

Use the original SDC every time. Carry source, polarity, isolated gate,
tap order, restoration and the exact registered endpoint must all agree.
"""

import argparse
import re
import subprocess
from pathlib import Path

from asic.carryline.timing import (
    DIRECTIONS,
    OBSERVATIONS,
    PERIOD,
    check_base,
    fs,
    invocation,
    names,
    pack,
    rows,
    unpack,
)
from characterization.exercise.polarity import SENSE
from characterization.library import verify
from characterization.toggle.run import library
from manufacturing.comparison import CORNERS
from manufacturing.records import formatted

from . import stage
from .stage import ROOT, digest, require

OUT = ROOT / "build/carryspan-extract"
REPORTS = ROOT / "build/carryline-reports"
GATES = {"arithmetic": "arithmetic_gate", "bypass": "bypass_gate"}


def groups(width=128):
    require(width in (64, 128, 256), "bank width")
    return [(f"lane_{j}", range(32 * j, 32 * j + 32)) for j in range(width // 32)] + [
        ("taps", range(width + 42, width + 58))
    ]


def size(census):
    width = len(census["state"]) - 78
    require(
        width in (64, 128, 256)
        and census["tap_indices"] == list(stage.TAPS)
        and set(census["branches"]) == set(GATES.values()),
        "isolated bank",
    )
    return width


def program(census, view):
    state = census["state"]
    launch = census["source"]
    width = size(census)
    carry = width + 32
    require(
        view in ("base", *OBSERVATIONS) and launch == state[carry],
        "view",
    )
    head = (
        (ROOT / "manufacturing/extra.tcl").read_text().split("if {$::env(SV_PHASE)")[0]
    )
    require(
        "report_parasitic_annotation" in head and "reg_$kind.json" in head, "STA setup"
    )
    args = "-group_path_count 4096 -endpoint_path_count 1 -digits 8 -format json"
    if view == "base":
        others = names(state[:carry] + state[carry + 1 :], "/CLK")
        tail = names(state[width : width + 42] + state[width + 58 :], "/D")
        return (
            head
            + f"""
report_checks -path_delay max -from {others} -to [all_registers -data_pins] {args} > rest.json
report_checks -path_delay max -from {names([launch], "/CLK")} -to {tail} {args} > echo.json
puts "CARRYLINE_DONE"
"""
        )
    # Start a clean process for each held command. Do not mutate the SDC to
    # waive a check. Only the dedicated source paths are measured below.
    lines = head.split("check_setup -verbose")[0].splitlines()
    lines.append("set_case_analysis 1 [get_ports {ena rst_n}]")
    for k in range(8):
        lines.append(f"set_case_analysis {(193 >> k) & 1} [get_ports {{uio_in[{k}]}}]")
    # Control pins take their settled post-launch, pre-capture values.
    # The pending flag also has to arrive ahead of the sample. Its actual
    # timing is covered without case analysis in the base view.
    for offset in [*range(34, 42), *range(74, 78)]:
        i = width + offset
        val = int(offset in (34, 35, 36, 37, 75) or (offset == 41 and view == "bypass"))
        lines.append(f"set_case_analysis {val} " + names([state[i]], "/Q"))
    for direction in DIRECTIONS:
        for endpoint, indices in groups(width):
            through = names(
                [
                    census["ordered_cells"][stage.TAPS[0] - 1]
                    if endpoint == "taps"
                    else GATES[view]
                ],
                "/X",
            )
            indices = [state[j] for j in indices]
            lines.append(
                "report_checks -path_delay max -from "
                + names([launch], "/CLK")
                + f" -{direction}_through {through} -to {names(indices, '/D')} {args} > {endpoint}_{direction}.json"
            )
    lines.append('puts "CARRYLINE_DONE"')
    return "\n".join(lines) + "\n"


def directed(payload, census, view, *, direct_bypass=None):
    width = size(census)
    require(
        direct_bypass == census.get("direct_bypass_stage")
        and (
            direct_bypass is None
            or (
                type(direct_bypass) is int
                and width == 64
                and direct_bypass in (108, 112)
            )
        ),
        "bypass depth and topology",
    )
    direct = view == "bypass" and direct_bypass is not None
    gate_stage = direct_bypass if direct else 112
    require(
        set(payload) == {f"{k}_{d}.json" for k, _ in groups(width) for d in DIRECTIONS},
        "held reports",
    )
    result = {}
    expected = census["ordered_cells"]
    for direction in DIRECTIONS:
        selected = []
        for group, keys in groups(width):
            paths = rows(payload[f"{group}_{direction}.json"], census)
            require(
                set(paths) == set(keys),
                f"{group} missing {direction} endpoints {sorted(set(keys) - set(paths))}",
            )
            for j in keys:
                i, req, item = paths[j]
                path = item["source_path"]
                depth = gate_stage if j < width else stage.TAPS[j - width - 42]
                designed = [p for p in path if re.fullmatch(r"delay_\d{3}/X", p["pin"])]
                require(
                    i == width + 32
                    and [p["pin"][:-2] for p in designed] == expected[:depth],
                    f"wrong source or chain, endpoint {j}",
                )
                polarity = "0" if direction == "rise" else "1"
                require(
                    all(SENSE[p["sv_transition"]] == polarity for p in designed),
                    "wrong direction",
                )
                branch = [p for p in path if p["pin"] == census["fork"] + "/X"]
                require(
                    len(branch) == int(j < width and not direct)
                    and all(SENSE[p["sv_transition"]] == polarity for p in branch),
                    "wrong branch",
                )
                require(
                    path[0]["pin"] == census["source"] + "/Q"
                    and SENSE[path[0]["sv_transition"]] == polarity,
                    "wrong launch",
                )
                require(path[-1]["pin"] == census["state"][j] + "/D", "endpoint")
                require(0 < req < PERIOD, "out of range")
                isolated = [
                    p
                    for p in path
                    if p["pin"].split("/")[0] in GATES.values()
                    and p["pin"].endswith("/X")
                ]
                require(
                    [x["pin"] for x in isolated]
                    == ([GATES[view] + "/X"] if j < width else [])
                    and all(SENSE[x["sv_transition"]] == polarity for x in isolated),
                    "incorrect isolated gate",
                )
                repairs = [
                    p["pin"].split("/")[0]
                    for p in path
                    if re.fullmatch(r"hold\d+/X", p["pin"])
                ]
                selected.append(
                    {
                        "end": j,
                        "period_fs": req,
                        "last_stage_fs": fs(designed[-1]["arrival"]),
                        "branch_fs": fs(branch[0]["arrival"]) if branch else None,
                        "isolation_fs": fs(isolated[0]["arrival"])
                        if isolated
                        else None,
                        "end_direction": SENSE[path[-1]["sv_transition"]],
                        "hold_cells": repairs,
                        "path": digest(formatted([p["pin"] for p in path])),
                    }
                )
        require(
            len({x["last_stage_fs"] for x in selected[:width]}) == 1
            and len({x["branch_fs"] for x in selected[:width]}) == 1,
            "unmatched carry prefix",
        )
        result[direction] = selected
    return result


def summarize(raw, doc):
    census = doc["registers"]
    require(set(raw) == {"base", *OBSERVATIONS}, "views")
    width = size(census)
    fault = doc["fanout"]
    if fault["violations"]:
        require(
            width == 256
            and doc["mode"] == "carryflipjoint"
            and doc["electrical_exception"] is True
            and fault["violations"] == 1
            and (fault["pin"], fault["limit"], fault["actual"])
            == ("fanout330/X", 8, 9),
            "unregistered fanout error",
        )
    base = check_base(
        raw["base"], census, fault["violations"], width=width, repeated=width == 256
    )
    directed_data = {k: directed(raw[k], census, k) for k in OBSERVATIONS}
    for d in DIRECTIONS:
        require(
            directed_data["arithmetic"][d][width:]
            == directed_data["bypass"][d][width:],
            "setting changed the independent taps",
        )
    return {"unrestricted": base, **directed_data}


def record(mode, files, corner, sta):
    doc = files[0]
    raw = {}
    rc = {
        "schema": "sv-carryspan-raw-1",
        "mode": mode,
        "corner": corner,
        "physical": False,
        "approved": False,
        "library": digest(library(corner).read_bytes()),
        "report_sha256": digest(formatted(doc)),
        "views": {},
    }
    width = size(doc["registers"])
    stem = REPORTS / f"{mode}-{corner}"
    for view in ("base", *OBSERVATIONS):
        data = invocation(
            sta,
            files,
            OUT / mode / corner / view,
            corner,
            view,
            query=program,
            count=width + 78,
        )
        raw[view] = data
        rc["views"][view] = {
            "program": digest(program(doc["registers"], view).encode()),
            "files": {key: pack(b) for key, b in data.items()},
        }
        print(mode, corner, view, {k: len(b) for k, b in data.items()}, flush=True)
    with stem.with_suffix(".json").open("xb") as handle:
        handle.write(formatted(rc))
    result = summarize(raw, doc)
    with stem.with_suffix(".rpt").open("xb") as handle:
        handle.write(formatted(result))
    print(
        "::notice title=Carryspan timing::",
        mode,
        corner,
        result["unrestricted"],
        max(
            v["period_fs"] for d in DIRECTIONS for v in result["arithmetic"][d][:width]
        ),
        flush=True,
    )


def decode(item, mode, corner, doc):
    require(
        item["schema"] == "sv-carryspan-raw-1"
        and item["mode"] == mode
        and item["corner"] == corner
        and item["physical"] is item["approved"] is False
        and item["library"] == digest(library(corner).read_bytes())
        and item["report_sha256"] == digest(formatted(doc)),
        "changed input",
    )
    reports = {}
    for view, detail in item["views"].items():
        require(
            detail["program"] == digest(program(doc["registers"], view).encode()),
            "changed timing query",
        )
        reports[view] = {name: unpack(x) for name, x in detail["files"].items()}
    return summarize(reports, doc)


def run(sta, fetch=False):
    from .delivery import RUNS, read

    REPORTS.mkdir(parents=True, exist_ok=False)
    verify(fetch)
    errors = []
    for mode in RUNS:
        files = read(mode, fetch)
        for corner in CORNERS:
            try:
                record(mode, files, corner, sta)
            except (
                ValueError,
                KeyError,
                RuntimeError,
                IndexError,
                subprocess.SubprocessError,
            ) as err:
                message = " ".join(str(err).split())[-460:]
                errors.append((mode, corner, message))
                print(f"::error title=Carryspan {mode} {corner}::{message}", flush=True)
    require(not errors, "missing views " + str(errors))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--sta", type=Path, required=True)
    options = cli.parse_args()
    run(options.sta.resolve(), options.fetch)
