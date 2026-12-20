"""Extract per-polarity, per-lane timing from unmodified, routed IHP netlists."""

import argparse
import base64
import json
import re
import subprocess
import zlib
from decimal import Decimal
from pathlib import Path

from characterization.exercise.polarity import SENSE
from characterization.library import verify
from characterization.toggle.run import library
from manufacturing.comparison import CORNERS
from manufacturing.records import formatted

from .delivery import RUNS, read
from .stage import ROOT, digest, require

DIRECTIONS = ("rise", "fall")
OBSERVATIONS = ("filter", "bypass")
PERIOD = 125_000_000
OUT = ROOT / "build/offset-extract"
REPORTS = ROOT / "build/offset-reports"


def names(group, suffix):
    value = " ".join(x + suffix for x in group)
    require(value and re.fullmatch(r"[\w /]+", value), "invalid query")
    return "[get_pins {" + value + "}]"


def program(census, view):
    state = census["state"]
    launch = census["source"]
    require(
        view in ("base", *OBSERVATIONS) and launch == state[80] and len(state) == 124,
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
        others = names(state[:80] + state[81:], "/CLK")
        tail = names(state[80:], "/D")
        return (
            head
            + f"""
report_checks -path_delay max -from {others} -to [all_registers -data_pins] {args} > rest.json
report_checks -path_delay max -from {names([launch], "/CLK")} -to {tail} {args} > echo.json
puts "OFFSET_DONE"
"""
        )
    # Start a clean process for each held command. Do not mutate the SDC to
    # waive a check. Only the dedicated source paths are measured below.
    lines = head.split("check_setup -verbose")[0].splitlines()
    lines.append("set_case_analysis 1 [get_ports {ena rst_n}]")
    for k in range(8):
        lines.append(f"set_case_analysis {(32 >> k) & 1} [get_ports {{uio_in[{k}]}}]")
    # Control pins take their settled post-launch, pre-capture values.
    # The pending flag also has to arrive ahead of the sample. Its actual
    # timing is covered without case analysis in the base view.
    for i in [*range(96, 104), *range(120, 124)]:
        val = int(i in (96, 97, 98, 99, 121) or (i == 103 and view == "bypass"))
        lines.append(f"set_case_analysis {val} " + names([state[i]], "/Q"))
    for direction in DIRECTIONS:
        for endpoint, indices, through in [
            ("lanes", state[:64], names([census["fork"]], "/X")),
            ("taps", state[64:80], names([census["ordered_cells"][109]], "/X")),
        ]:
            lines.append(
                "report_checks -path_delay max -from "
                + names([launch], "/CLK")
                + f" -{direction}_through {through} -to {names(indices, '/D')} {args} > {endpoint}_{direction}.json"
            )
    lines.append('puts "OFFSET_DONE"')
    return "\n".join(lines) + "\n"


def pack(raw):
    return base64.b64encode(zlib.compress(raw, 6)).decode("ascii")


def unpack(s):
    decoder = zlib.decompressobj()
    data = decoder.decompress(base64.b64decode(s, validate=True), 48_000_000)
    require(
        decoder.eof and not decoder.unconsumed_tail and not decoder.unused_data,
        "compressed report",
    )
    return data


def invocation(sta, files, folder, corner, view):
    doc = files[0]
    script = program(doc["registers"], view)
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
        and b"OFFSET_DONE" in out
        and b"REGISTER_CENSUS 124" in out
        and b"Error:" not in out
        and b"Warning:" not in out,
        out[-1400:].decode(errors="replace"),
    )
    return {
        k.name: k.read_bytes()
        for k in sorted(folder.iterdir())
        if k.suffix in {".json", ".rpt"}
    }


def fs(value):
    v = Decimal(value) * 10**15
    require(v.is_finite(), "non-finite timing quantity")
    return round(v)


def rows(raw, census, kind="max"):
    records = json.loads(raw, parse_float=Decimal)["checks"]
    index = {name: i for i, name in enumerate(census["state"])}
    found = {}
    for row in records:
        start, end = row["startpoint"], row["endpoint"]
        require(
            start.endswith("/Q")
            and end.endswith("/D")
            and row["path_type"] == kind
            and row["type"] == "check"
            and start[:-2] in index
            and end[:-2] in index,
            "wrong check",
        )
        source, target = index[start[:-2]], index[end[:-2]]
        require(target not in found, "multiple paths to one endpoint")
        slack = fs(row["slack"])
        found[target] = (source, PERIOD - slack if kind == "max" else slack, row)
    return found


def check_base(payload, census):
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
    for name in ("setup", "fanout", "limits"):
        require(
            not payload[name + ".rpt"].strip(),
            "unconstrained or electrical exception " + name,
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
    require(set(reg) == set(hold) == set(range(124)), "incomplete register endpoints")
    setup = min(PERIOD - r[1] for r in reg.values())
    minhold = min(r[1] for r in hold.values())
    require(setup > 0 and minhold > 0, "unrestricted register timing failed")
    rest = rows(payload["rest.json"], census)
    echo = rows(payload["echo.json"], census)
    require(
        set(rest) | set(echo) == set(reg)
        and all(r[0] != 80 for r in rest.values())
        and all(k >= 80 and r[0] == 80 for k, r in echo.items()),
        "nonmeasurement coverage",
    )
    controls = max((p, i, j) for b in (rest, echo) for j, (i, p, _) in b.items())
    return {
        "setup_slack_fs": setup,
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
        set(payload)
        == {f"{k}_{d}.json" for k in ("lanes", "taps") for d in DIRECTIONS},
        "held reports",
    )
    result = {}
    expected = census["ordered_cells"]
    for direction in DIRECTIONS:
        selected = []
        for group, keys in (("lanes", range(64)), ("taps", range(64, 80))):
            paths = rows(payload[f"{group}_{direction}.json"], census)
            require(
                set(paths) == set(keys),
                f"{group} missing {direction} endpoints {sorted(set(keys) - set(paths))}",
            )
            for j in keys:
                i, req, item = paths[j]
                path = item["source_path"]
                depth = 112 if j < 64 else 110 + j - 64
                designed = [p for p in path if re.fullmatch(r"delay_\d{3}/X", p["pin"])]
                require(
                    i == 80 and [p["pin"][:-2] for p in designed] == expected[:depth],
                    f"wrong source or chain, endpoint {j}",
                )
                polarity = "0" if direction == "rise" else "1"
                require(
                    all(SENSE[p["sv_transition"]] == polarity for p in designed),
                    "wrong direction",
                )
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
                        "end_direction": SENSE[path[-1]["sv_transition"]],
                        "hold_cells": repairs,
                        "path": digest(formatted([p["pin"] for p in path])),
                    }
                )
        result[direction] = selected
    return result


def summarize(raw, doc):
    census = doc["registers"]
    require(set(raw) == {"base", *OBSERVATIONS}, "views")
    base = check_base(raw["base"], census)
    directed_data = {k: directed(raw[k], census) for k in OBSERVATIONS}
    for d in DIRECTIONS:
        require(
            directed_data["filter"][d][64:] == directed_data["bypass"][d][64:],
            "setting changed the independent taps",
        )
    return {"unrestricted": base, **directed_data}


def record(mode, files, corner, sta):
    doc = files[0]
    raw = {}
    rc = {
        "schema": "sv-offset-raw-1",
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
        "::notice title=Offset timing::",
        mode,
        corner,
        result["unrestricted"],
        max(v["period_fs"] for d in DIRECTIONS for v in result["filter"][d][:64]),
        flush=True,
    )


def decode(item, mode, corner, doc):
    require(
        item["schema"] == "sv-offset-raw-1"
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
                print(f"::error title=Offset {mode} {corner}::{message}", flush=True)
    require(not errors, "missing views " + str(errors))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--sta", type=Path, required=True)
    options = cli.parse_args()
    run(options.sta.resolve(), options.fetch)
