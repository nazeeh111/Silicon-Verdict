"""Publish the complete control and candidate period matrix, without device claims."""

import argparse
import json
import re

from manufacturing import monitor
from manufacturing.records import digest, require
from . import physical, screen
from ..study import BANKS


FOLDER = monitor.ROOT / "docs/controls"
TASKS = {"add": "A + B", "fir35": "3A + 5B", "sub": "A − B", "fir57": "5A + 7B"}
PLOTS = ("binary", "johnson")


def extract(record, lanes):
    result = {}
    for mode in ("held", "reg"):
        result[mode] = {}
        for corner in screen.CORNERS:
            timing = record["timing"][corner][mode]
            t, limit = screen.signs(timing)
            result[mode][corner] = dict(
                lanes=[t[lane] for lane in lanes],
                control=limit,
                role=timing["limiting"],
            )
    return result


def assemble(after):
    tasks = []
    sources = {}
    for case, builder in physical.TRIALS.items():
        spec = builder.verify_sources()
        binary = json.loads(builder.PUBLIC.read_bytes())
        new = after[case]
        sources[case] = {
            name: d["gds_sha256"] for name, d in zip(PLOTS, (binary, new), strict=True)
        }
        for j, (task, bank) in enumerate(zip(binary["tasks"], BANKS, strict=True)):
            lanes = sorted(lane for pair in bank for lane in pair)
            require(
                [tuple((lanes[i], lanes[-1 - i])) for i in range(3)] == list(bank)
                and lanes == list(range(lanes[0], lanes[0] + 6)),
                "unmatched replicas",
            )
            v = [spec["implementations"][f"set{j}_design{i}"] for i in range(3)]
            require(all(entry["task"] == task for entry in v), "invalid task")
            methods = [entry["method"] for entry in v]
            require(
                methods[0] == "direct"
                and methods[2] == "graph"
                and methods[1] in ("select", "prefix", "ripple"),
                "unknown candidate",
            )
            tasks.append(
                dict(
                    key=task,
                    name=TASKS[task],
                    methods=methods,
                    first=lanes[0],
                    binary=extract(binary, lanes),
                    johnson=extract(new, lanes),
                )
            )
    require([t["key"] for t in tasks] == list(TASKS), "incomplete task inventory")
    return dict(tasks=tasks, units="fs", physical=False, layouts=sources)


def export(write=False):
    data = assemble(monitor.validated())
    raw = (
        "window.SV_CONTROLS = "
        + json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))
        + ";\n"
    ).encode()
    target = FOLDER / "data.js"
    if write:
        target.write_bytes(raw)
    require(target.read_bytes() == raw, "different timing matrix")
    html = FOLDER / "index.html"
    expected = html.read_text()
    for member in ("data.js", "controls.css", "controls.js", "../research.css"):
        tag = digest((FOLDER / member).read_bytes())[:12]
        expected, n = re.subn(
            '"' + re.escape(member) + r'(?:\?v=[a-f0-9]{12})?"',
            '"' + member + "?v=" + tag + '"',
            expected,
        )
        require(n == 1, "changed asset " + member)
    if write:
        html.write_text(expected)
    require(html.read_text() == expected, "outdated assets")
    print(
        "PASS 288 candidate periods and their control limits match the four routed estimates"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    export(parser.parse_args().write)
