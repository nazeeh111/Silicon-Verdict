"""Extract per-polarity, per-lane timing from unmodified, routed IHP netlists."""

import argparse
import re
import subprocess
from pathlib import Path

from asic.offset.timing import DIRECTIONS, PERIOD, fs, names, pack, rows, unpack
from characterization.exercise.polarity import SENSE
from characterization.library import verify
from characterization.toggle.run import library
from manufacturing.comparison import CORNERS
from manufacturing.records import formatted

from .delivery import RUNS, read
from .stage import ROOT, digest, require

OBSERVATIONS = ("arithmetic", "bypass")
OUT = ROOT / "build/carryline-extract"
REPORTS = ROOT / "build/carryline-reports"


def groups():
    return [(f"lane_{j}", range(32 * j, 32 * j + 32)) for j in range(8)] + [
        ("taps", range(298, 314))
    ]


def program(census, view):
    state = census["state"]
    launch = census["source"]
    require(
        view in ("base", *OBSERVATIONS) and launch == state[288] and len(state) == 334,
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
        others = names(state[:288] + state[289:], "/CLK")
        tail = names(state[256:298] + state[314:], "/D")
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
    for i in [*range(290, 298), *range(330, 334)]:
        val = int(i in (290, 291, 292, 293, 331) or (i == 297 and view == "bypass"))
        lines.append(f"set_case_analysis {val} " + names([state[i]], "/Q"))
    for direction in DIRECTIONS:
        for endpoint, indices in groups():
            through = names(
                [
                    census["ordered_cells"][109]
                    if endpoint == "taps"
                    else census["fork"]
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


def invocation(sta, files, folder, corner, view, *, query=program, count=334):
    doc = files[0]
    script = query(doc["registers"], view)
    folder.mkdir(parents=True, exist_ok=False)
    for name, data in zip(("chip.v", "chip.sdc", "chip.spef"), files[1:4], strict=True):
        (folder / name).write_bytes(data)
    (folder / "cells.lib").write_bytes(library(corner).read_bytes())
    (folder / "check.tcl").write_text(script)
    proc = subprocess.run(
        [sta, "-no_init", "-no_splash", "-exit", "check.tcl"],
        cwd=folder,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        timeout=600,
    )
    out = proc.stdout
    (folder / "log.txt").write_bytes(out)
    require(
        proc.returncode == 0
        and b"CARRYLINE_DONE" in out
        and f"REGISTER_CENSUS {count}".encode() in out.splitlines()
        and b"Error:" not in out
        and b"Warning:" not in out,
        out[-1400:].decode(errors="replace"),
    )
    return {
        k.name: k.read_bytes()
        for k in sorted(folder.iterdir())
        if k.suffix in {".json", ".rpt"}
    }


def fanout_row(line, adverse, repeated=False):
    if repeated:
        require(not adverse, "unrecognized combined fault")
        return bool(
            re.fullmatch(r"fanout330/X 8(?:\.0+)? 9(?:\.0+)? \(VIOLATED\)", line)
        )
    pattern = (
        r"^fanout440/X 7(?:\.0+)? 8(?:\.0+)? "
        if adverse
        else r"^fanout301/X 8(?:\.0+)? 9(?:\.0+)? "
    )
    return re.match(pattern, line) is not None and "VIOLATED" in line


def check_base(
    payload, census, expected_faults, *, width=256, adverse=False, repeated=False
):
    require(width in (64, 128, 256), "unexpected register bank")
    source = width + 32
    necessary = {
        "reg_max.json",
        "reg_min.json",
        "rest.json",
        "echo.json",
        "annotation.rpt",
        "limits.rpt",
        "pulse.rpt",
        "setup.rpt",
        "fanout.rpt",
    }
    require(set(payload) == necessary, "incomplete unrestricted reports")
    for name in ("setup", "limits"):
        require(
            not payload[name + ".rpt"].strip(),
            "unconstrained or electrical exception " + name,
        )
    fanout = payload["fanout.rpt"].decode().strip()
    violations = [
        " ".join(line.split()) for line in fanout.splitlines() if "VIOLATED" in line
    ]
    require(
        len(violations) == expected_faults
        and (
            not fanout
            if expected_faults == 0
            else all(fanout_row(line, adverse, repeated) for line in violations)
        ),
        "unexpected fanout " + fanout[-350:],
    )
    pulse = payload["pulse.rpt"]
    require(b"slack (MET)" in pulse and b"VIOLATED" not in pulse, "pulse width")
    messages = payload["annotation.rpt"].decode().strip().splitlines()
    opens = [s.strip() for s in messages[1:-1]]
    require(
        messages[0] == f"Found {len(opens)} unannotated drivers."
        and messages[-1] == "Found 0 partially unannotated drivers."
        and all(re.fullmatch(r"clkload\d+/[XY]", k) for k in opens),
        "SPEF annotation",
    )
    reg = rows(payload["reg_max.json"], census)
    hold = rows(payload["reg_min.json"], census, "min")
    require(
        set(reg) == set(hold) == set(range(width + 78)), "incomplete register endpoints"
    )
    setup = min(PERIOD - r[1] for r in reg.values())
    minhold = min(r[1] for r in hold.values())
    require(setup > 0 and minhold > 0, "unrestricted register timing failed")
    rest = rows(payload["rest.json"], census)
    echo = rows(payload["echo.json"], census)
    require(
        set(rest) | set(echo) == set(reg)
        and all(r[0] != source for r in rest.values())
        and all(
            (width <= k < width + 42 or k >= width + 58) and r[0] == source
            for k, r in echo.items()
        ),
        "nonmeasurement coverage",
    )
    controls = max((p, i, j) for b in (rest, echo) for j, (i, p, _) in b.items())
    return {
        "setup_slack_fs": setup,
        "fanout_violations": violations,
        "hold_slack_fs": minhold,
        "rest": len(rest),
        "echo": len(echo),
        "open_clock_loads": opens,
        "control_fs": controls[0],
        "control_source": controls[1],
        "control_destination": controls[2],
    }


def directed(payload, census):
    require(
        set(payload) == {f"{k}_{d}.json" for k, _ in groups() for d in DIRECTIONS},
        "held reports",
    )
    result = {}
    expected = census["ordered_cells"]
    for direction in DIRECTIONS:
        selected = []
        for group, keys in groups():
            paths = rows(payload[f"{group}_{direction}.json"], census)
            require(
                set(paths) == set(keys),
                f"{group} missing {direction} endpoints {sorted(set(keys) - set(paths))}",
            )
            for j in keys:
                i, req, item = paths[j]
                path = item["source_path"]
                depth = 112 if j < 256 else 110 + j - 298
                designed = [p for p in path if re.fullmatch(r"delay_\d{3}/X", p["pin"])]
                require(
                    i == 288 and [p["pin"][:-2] for p in designed] == expected[:depth],
                    f"wrong source or chain, endpoint {j}",
                )
                polarity = "0" if direction == "rise" else "1"
                require(
                    all(SENSE[p["sv_transition"]] == polarity for p in designed),
                    "wrong direction",
                )
                branch = [p for p in path if p["pin"] == census["fork"] + "/X"]
                require(
                    len(branch) == int(j < 256)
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
                        "end_direction": SENSE[path[-1]["sv_transition"]],
                        "hold_cells": repairs,
                        "path": digest(formatted([p["pin"] for p in path])),
                    }
                )
        require(
            len({x["last_stage_fs"] for x in selected[:256]}) == 1
            and len({x["branch_fs"] for x in selected[:256]}) == 1,
            "unmatched carry prefix",
        )
        result[direction] = selected
    return result


def summarize(raw, doc):
    census = doc["registers"]
    require(set(raw) == {"base", *OBSERVATIONS}, "views")
    adverse = doc.get("mode") == "carryflipseven"
    if adverse:
        require(
            doc["electrical_exception"] is True
            and doc["fanout"]["violations"] == 1
            and doc["fanout"]["pin"] == "fanout440/X"
            and doc["applied_max_fanout"] == 7
            and doc["fanout"]["limit"] == 7
            and doc["fanout"]["actual"] == 8,
            "fanout control missing",
        )
    base = check_base(raw["base"], census, doc["fanout"]["violations"], adverse=adverse)
    directed_data = {k: directed(raw[k], census) for k in OBSERVATIONS}
    for d in DIRECTIONS:
        require(
            directed_data["arithmetic"][d][256:] == directed_data["bypass"][d][256:],
            "setting changed the independent taps",
        )
    return {"unrestricted": base, **directed_data}


def record(mode, files, corner, sta):
    doc = files[0]
    raw = {}
    rc = {
        "schema": "sv-carryline-raw-1",
        "mode": mode,
        "corner": corner,
        "physical": False,
        "approved": False,
        "library": digest(library(corner).read_bytes()),
        "report_sha256": digest(formatted(doc)),
        "views": {},
    }
    stem = REPORTS / f"{mode}-{corner}"
    for view in ("base", *OBSERVATIONS):
        data = invocation(sta, files, OUT / mode / corner / view, corner, view)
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
        "::notice title=Carryline timing::",
        mode,
        corner,
        result["unrestricted"],
        max(v["period_fs"] for d in DIRECTIONS for v in result["arithmetic"][d][:256]),
        flush=True,
    )


def decode(item, mode, corner, doc):
    require(
        item["schema"] == "sv-carryline-raw-1"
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
                print(f"::error title=Carryline {mode} {corner}::{message}", flush=True)
    require(not errors, "missing views " + str(errors))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--sta", type=Path, required=True)
    options = cli.parse_args()
    run(options.sta.resolve(), options.fetch)
