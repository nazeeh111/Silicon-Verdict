"""A small, artificial pair of conventional JSON and text reports for local practice."""

import csv
import io
import json

from . import opensta as reader


def make_example():
    """A synthetic 17-bit signed result encoded as an unsigned word.

    The emitted precision mirrors eight-digit OpenSTA reporting. Nominal
    reference period is 1,000 ps, already including 40 ps uncertainty.
    """
    files = {}
    sheet = io.StringIO(newline="")
    writer = csv.DictWriter(sheet, fieldnames=reader.HEADER, lineterminator="\n")
    writer.writeheader()

    def pin(instance, terminal, ps):
        return {
            "instance": instance,
            "pin": instance + "/" + terminal,
            "arrival": float(format(reader.single(ps * 1e-12), ".8e")),
        }

    def make(name, arrival, required, kind):
        path = [
            pin("src", "Q", 66),
            pin("sum/b0", "A", 98),
            pin("sum/b0", "Y", 284),
            pin(name, "D", arrival),
        ]
        slack = reader.single(
            reader.single(required * 1e-12) - reader.single(arrival * 1e-12)
        )
        sign = 1 if kind == "max" else -1
        return {
            "type": "check",
            "source_path": path,
            "source_clock_path": [pin("", "clk", 0), pin("src", "CLK", 25)],
            "target_clock_path": [pin("", "clk", 0), pin(name, "CLK", 25)],
            "path_type": kind,
            "source_clock": "drive",
            "target_clock": "drive",
            "source_clock_edge": "rise",
            "target_clock_edge": "rise",
            "startpoint": "src/Q",
            "endpoint": name + "/D",
            "data_arrival_time": path[-1]["arrival"],
            "slack": float(format(sign * slack, ".8e")),
            "required_time": float(format(reader.single(required * 1e-12), ".8e")),
            "crpr": 0,
            "margin": 40e-12 if kind == "max" else 15e-12,
        }

    minimum = make("limiting", 114, 80, "min")
    files["early.json"] = json.dumps({"checks": [minimum]}).encode()
    for lane, method, delay in [
        ("lsb", "sparse", 560),
        ("carry", "tree", 793),
        ("scan", "control", 638),
    ]:
        report = make(lane, delay, 945, "max")
        rpt = "Startpoint: src\nEndpoint: " + lane + "\nPath Type: max\n"
        for p, edge in zip(report["source_path"], ["v", "v", "^", "^"], strict=True):
            rpt += (
                f"   0.02300000   {p['arrival'] * 1e9:.8f}  {edge} {p['pin']} (cell)\n"
            )
        files[lane + ".json"] = json.dumps({"checks": [report]}).encode()
        files[lane + ".rpt"] = rpt.encode()
        row = {
            "case": "FIR17",
            "run": "op1",
            "stimulus": "hi",
            "lane": lane,
            "method": method,
            "weight": 7,
            "clock": "single",
            "timing_clock": "drive",
            "period_ps": "1000",
            "uncertainty_ps": "40",
            "setup_file": lane + ".json",
            "hold_file": "early.json",
            "setup_count": 1,
            "hold_count": 1,
            "directions_file": lane + ".rpt",
        }
        if method != "control":
            row.update(
                startpoint="src/Q",
                endpoint=lane + "/D",
                launch="fall",
                bit=16,
                held=1,
                before=0,
                after="0x10001",
            )
        writer.writerow(row)
    return sheet.getvalue().encode(), files
