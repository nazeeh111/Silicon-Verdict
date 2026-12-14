"""Replay the 27 single-bit commands on both signed layouts before querying delays."""

import argparse
import gzip
import json
import tempfile
from collections import defaultdict
from pathlib import Path

from asic.recurrence import gates
from characterization.library import verify
from manufacturing.devices.sources import GATES
from manufacturing.panels.bounds import package
from manufacturing.records import digest, formatted, require

from . import delivery, panel, recount, shared, stage

OUTPUT = panel.RECORDS / "directed.json.gz"
PIN = "f9323024e89c4bf670ea80a41acec0cad43d19005cec66c250afbb2778c9b336"


def selected(book):
    seen = {}
    for name in panel.ARMS:
        group = book["arms"][name]
        choices = {
            **{f"draw{i}": r for i, r in enumerate(group["draw"])},
            **({"target": group["target"]} if group["target"] else {}),
        }
        for tag, r in choices.items():
            a, b = r["ab"]
            x, y = group["coefficients"]
            c = (x * a + y * b) & 255
            d = (x * a + y * c) & 255
            require(
                [b, c, d] == r["states"]
                and b ^ c == 1 << r["launch"]
                and (c ^ d) >> r["bit"] & 1,
                "command",
            )
            for side in panel.SIDES:
                for v in r["paths"][side]:
                    start = v["path"][0]
                    final = v["path"][-1]
                    require(
                        start[1] == (b >> r["launch"] & 1)
                        and start[2] == v["launch_q"]
                        and final[1] == (c >> r["bit"] & 1)
                        and final[3] == v["capture_d"]
                        and v["output"] == r["bit"]
                        and v["case"].keys() == v["side"].keys(),
                        "input, capture or side pin",
                    )
            seen[name + "-" + tag] = r
    return seen


def probes(book, side):
    arms = recount.read(panel.PANEL)["arms"]
    extra = defaultdict(list)
    rows = selected(book)
    for v in rows.values():
        extra[tuple(v["ab"])].extend(v["paths"][side])
    report = recount.read(delivery.ROOT / (side + "-report.json"))
    require(report["gds_sha256"] == book["gds"][side], "wrong assignment")
    return (
        {"arms": {}, "panel": "assignment", "net": report["netlist"]},
        {"arms": {}},
        {
            "extra": dict(sorted(extra.items())),
            "words": lambda a, b, n: stage.closed(arms, a, b, n),
        },
    )


def run(book, side, dest, net):
    view, ref, opts = probes(book, side)
    result = gates.simulate(dest, net, view, ref, **opts)
    return {
        "result": result,
        "logs": {f.stem: f.read_text() for f in dest.glob("*.log")},
    }


def audit(book, side, piece):
    view, ref, opts = probes(book, side)
    body, counts = gates.build(view, ref, **opts)
    reports = piece["result"]
    logs = piece["logs"]
    require(
        reports["testbench"] == digest(body.encode())
        and reports["netlist"] == view["net"]
        and reports["device_tested"] is False
        and reports["evidence"] == "functional_gate_simulation"
        and all(reports[k] == v for k, v in counts.items())
        and counts["directed_snapshots"] == 8 * len(selected(book))
        and counts["bus_reads"] == 96 * counts["words"]
        and set(logs) == {"bad_data", "extra_pulse", "reference"},
        "altered gate record",
    )
    mark = f"PASS trials={counts['trials']} checks={counts['bus_reads']}"
    require(
        logs["reference"].splitlines().count(mark) == 1
        and "FATAL:" not in logs["reference"],
        "missing reference",
    )
    for k, why in {
        "bad_data": "direction mismatch snapshot 1",
        "extra_pulse": "sel=0f expected=a3 actual=a7",
    }.items():
        require(
            reports["mutations"][k] == why
            and why in logs[k]
            and "FATAL:" in logs[k]
            and "PASS" not in logs[k],
            "changed mutation",
        )
    print(side, counts)


def check(record=False, live=False, fetch=False):
    book = shared.check()
    if record or live or fetch:
        verify(fetch)
        stage.OUT.mkdir(exist_ok=True, parents=True)
        temp = Path(tempfile.mkdtemp(dir=stage.OUT, prefix="directed-"))
        trials = {}
        for side in panel.SIDES:
            net = package(side, fetch)[0][GATES]
            trials[side] = run(book, side, temp / side, net)
            audit(book, side, trials[side])
        body = formatted(
            {
                "trials": trials,
                "study": shared.PIN,
                "physical": False,
                "approved": False,
            }
        )
        if record:
            require(PIN is None, "record frozen")
            with OUTPUT.open("xb") as f:
                f.write(gzip.compress(body, mtime=0))
            print("DIRECTED", digest(body))
        require(body == gzip.decompress(OUTPUT.read_bytes()), "different gate results")
    body = gzip.decompress(OUTPUT.read_bytes())
    require(digest(body) == PIN or (record and PIN is None), "gate evidence")
    data = json.loads(body)
    require(
        data["study"] == shared.PIN and data["physical"] is data["approved"] is False,
        "wrong exercise",
    )
    for side in panel.SIDES:
        audit(book, side, data["trials"][side])
    return book


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("record", "live", "fetch"):
        p.add_argument("--" + k, action="store_true")
    a = p.parse_args()
    check(a.record, a.live, a.fetch)
