"""Post-route lead timing with directed path verification at three corners."""

from decimal import Decimal
import re
import shutil
import subprocess
import json

from characterization.paired.replay import reference
from characterization.toggle.run import library
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, require
from .proof import state_map
from .stage import ROOT, TOP


def assumptions():
    return ["set_case_analysis 1 [get_ports {ena rst_n}]"] + [
        "set_case_analysis %d [get_ports {uio_in[%d]}]" % ((0x2F >> bit) & 1, bit)
        for bit in range(8)
    ]


def query(row, corner):
    require(corner in CORNERS, "unexpected library")
    lines = [
        "read_liberty ../" + corner + ".lib",
        "read_verilog ../chip.v",
        "link_design " + TOP,
        "read_sdc ../chip.sdc",
        "read_spef ../chip.spef",
        *assumptions(),
    ]
    for pin, value in sorted(row["case"].items()):
        reference(pin)
        require(value in (0, 1), "unknown side input")
        lines += [
            "set target [get_pins {" + pin + "}]",
            'if {[llength $target] != 1} { error "ambiguous side pin" }',
            f"set_case_analysis {value} $target",
        ]
    path = row["path"]
    for _, edge, start, end in path:
        require(edge in (0, 1), "edge type")
        reference(start)
        reference(end)
    require(path[0][2] == "ui_in[0]" and path[-1][3].endswith("/D"), "endpoint")
    origin = (
        "-rise_from" if not path[0][1] else "-fall_from"
    ) + " [get_ports {ui_in[0]}]"
    sink = (
        ("-rise_to" if not path[-1][1] else "-fall_to")
        + " [get_pins {"
        + path[-1][3]
        + "}]"
    )
    lines += [
        "report_checks -path_delay max "
        + origin
        + " "
        + sink
        + " -digits 8 -group_path_count 1 -endpoint_path_count 1 -format json > result.json",
        'puts "END_PROBE"',
    ]
    return "\n".join(lines) + "\n"


def requests(panels):
    queue = {}
    for panel in panels.values():
        for item in panel["classes"]:
            links = []
            for row in item["paths"]:
                queries = {}
                require(
                    row["path"][0][1] == (item["stimulus"][0] & 1),
                    "wrong source direction",
                )
                for c in CORNERS:
                    script = query(row, c)
                    tag = digest(script.encode())
                    other = queue.setdefault(tag, (row, script))
                    require(
                        other[0]["path"] == row["path"] and other[1] == script,
                        "ambiguous directed path",
                    )
                    queries[c] = tag
                links.append(queries)
            item["queries"] = links
    return queue


def tcl():
    # Keep the same electrical checks and unrestricted register paths as SV1.
    pre = (
        (ROOT / "manufacturing/extra.tcl").read_text().split("if {$::env(SV_PHASE)")[0]
    )
    require(
        pre.endswith("}\n") and "reg_$kind.json" in pre, "constraint template changed"
    )
    return (
        pre
        + "\n".join(assumptions())
        + """
foreach kind {max min} {
  report_checks -path_delay $kind -from [get_ports {ui_in[0]}] -to [all_registers -data_pins] -group_path_count 4096 -endpoint_path_count 1 -digits 8 -format json > select_$kind.json
}
puts "ACCUMULATOR_STA_DONE"
"""
    )


def summarize(text, reports):
    state = state_map(text)
    index = {ff + "/D": i for ff, (i, _) in state.items()}
    physical = {i for i in range(120) if 2 <= i // 8 <= 13 or i % 8 == 0}
    require(len(physical) == 99, "missing endpoint")
    summary = {}
    for group in ("reg", "select"):
        goals = set(range(124)) if group == "reg" else physical
        for kind in ("max", "min"):
            scores = {}
            checks = json.loads(reports[f"{group}_{kind}.json"], parse_float=Decimal)[
                "checks"
            ]
            for item in checks:
                src, end = item["startpoint"], item["endpoint"]
                require(
                    end in index
                    and item["type"] == "check"
                    and item["path_type"] == kind,
                    "path type",
                )
                bit = index[end]
                if group == "reg":
                    require(src.endswith("/Q") and src[:-2] in state, "bad launch")
                    owner = state[src[:-2]][0]
                    require(owner // 8 == bit // 8, "state in a different lane")
                else:
                    require(src == "ui_in[0]" and bit < 120, "foreign pin path")
                require(bit not in scores, "duplicate endpoint")
                slack = int(round(Decimal(item["slack"]) * 10**15))
                require(-2000000 < slack < 25000000, "slack out of scale")
                if group == "reg":
                    require(slack > 0, "clock slack")
                if kind == "max":
                    value = (20000000 if group == "reg" else 16000000) - slack
                else:
                    value = slack - (0 if group == "reg" else 4000000)
                scores[bit] = dict(
                    endpoint=end, startpoint=src, slack_fs=slack, interval_fs=value
                )
            require(
                goals <= set(scores),
                f"missing {group} {kind} {sorted(goals - set(scores))}",
            )
            summary[group + "_" + kind] = {str(i): scores[i] for i in sorted(scores)}
    # Taking all reachable reference endpoints is conservative if a disabled
    # mux arc remains in the report. Include both polarities in the maximum.
    controls = {
        int(k): row["interval_fs"]
        for k, row in summary["select_max"].items()
        if int(k) // 8 in (0, 1, 14)
    }
    require({0, 8, 112} <= set(controls), "missing control row")
    summary["reference_ceiling_fs"] = max(controls.values())
    return summary


def view(sta, folder, files, corner):
    folder.mkdir(exist_ok=True, parents=True)
    _, chip, sdc, spef, _ = files
    for name, blob in (("chip.v", chip), ("chip.spef", spef), ("chip.sdc", sdc)):
        (folder / name).write_bytes(blob)
    lib = library(corner)
    shutil.copyfile(lib, folder / "cells.lib")
    (folder / "report.tcl").write_text(tcl())
    result = subprocess.run(
        [sta, "-no_init", "-no_splash", "-exit", "report.tcl"],
        cwd=folder,
        timeout=240,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    log = result.stdout
    (folder / "report.log").write_text(log)
    require(
        result.returncode == 0
        and "Error:" not in log
        and "Warning:" not in log
        and "ACCUMULATOR_STA_DONE" in log
        and "REGISTER_CENSUS 124" in log,
        "OpenSTA failed\n" + log[-1200:],
    )
    reports = {
        p.name: p.read_text() for p in folder.iterdir() if p.suffix in (".rpt", ".json")
    }
    for name in ("fanout", "limits", "setup"):
        require(
            not reports[name + ".rpt"].strip(),
            "failed " + name + "\n" + reports[name + ".rpt"][:300],
        )
    require("slack (MET)" in reports["pulse.rpt"], "no pulse check")
    ann = reports["annotation.rpt"].strip().splitlines()
    missing = [ln.strip() for ln in ann[1:-1]]
    require(
        ann[-1] == "Found 0 partially unannotated drivers."
        and ann[0] == f"Found {len(missing)} unannotated drivers.",
        "annotation report",
    )
    for pin in missing:
        require(
            re.fullmatch(r"clkload\d+/[XY]", pin)
            and re.search(
                r"\b" + pin.split("/")[0] + r"\s+\(\.A\([^)]+\)\);", chip.decode()
            ),
            "unexpected missing load " + pin,
        )
    data = summarize(chip.decode(), reports)
    data.update(
        dummy_outputs=sorted(missing),
        library_sha256=digest(lib.read_bytes()),
        tcl_sha256=digest(tcl().encode()),
        corner=corner,
    )
    return data, reports
