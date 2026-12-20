"""Check each STA path with exact support counts and delay-file contrasts."""

import argparse
import json
from collections import Counter
from pathlib import Path

from asic.offset.excite import compare_taps, interval
from asic.recurrence import archives
from characterization.library import verify
from characterization.paired.search import DelayTables
from manufacturing.comparison import CORNERS
from manufacturing.records import formatted

from . import delivery, stage, timing
from .stage import digest, require
from .symbolic import TOTAL, Network, Space

COUNTS = {"carrysquare": (10439, 15042), "carryflipsquare": (10424, 15150)}
OUT = stage.ROOT / "build/carryline-reports"


class Timing(DelayTables):
    def __init__(self, net, raw, mode):
        wires, arcs = COUNTS[mode]
        self.read_tables(raw.decode(), net, (wires, arcs, 668, 668))

    def contributions(self, net, end, hops):
        """One variable per physical timing entry, including wire polarity."""
        parts = Counter()
        ranges = {}

        def add(key, limits, scale=1):
            require(ranges.setdefault(key, limits) == limits, "changed interval")
            parts[key] += scale

        def arc(n, p, d, scale=1):
            add(("arc", n, p, d), self.arcs[n, p, d], scale)

        def wire(n, p, d, scale=1):
            add(("net", n, p, d), self.interconnect(n, p, d), scale)

        launch, capture = net.state[288], net.state[end]
        arc(launch, "CLK", hops[0][2])
        for n, p, r, f in hops:
            wire(n, p, r)
            arc(n, p, f)
        last = hops[-1][3]
        wire(capture, "D", last)
        add(("setup", capture, last), self.setup[capture, last])
        add(("uncertainty",), (250, 250))
        for reg, factor in ((launch, 1), (capture, -1)):
            current, p = reg, "CLK"
            seen = set()
            while True:
                require(current not in seen, "clock cycle")
                seen.add(current)
                wire(current, p, 0, factor)
                d = net.source(current, p)
                if d == "clk":
                    break
                current, out = d.split(".")
                require(
                    out == "X" and net.kind[current].startswith("sg13cmos5l_buf_"),
                    "clock tree",
                )
                p = "A"
                arc(current, p, 0, factor)
        return {k: (v, ranges[k]) for k, v in parts.items() if v}


def subsets(rows, methods):
    require(len(rows) == 272, "row count")
    chosen = {"bit31": list(range(31, 256, 32)), "all": list(range(256))}
    for m in stage.PROGRAMS:
        indices = [k for k in range(256) if methods[k // 32] == m]
        require(len(indices) == 64, "copy count")
        worst = max(rows[k]["period_fs"] for k in indices)
        chosen[m] = [k for k in indices if rows[k]["period_fs"] == worst]
    chosen["together"] = [k for m in stage.PROGRAMS for k in chosen[m]]
    return chosen


def model(mode, corner, doc, net, traces, sdf, summary):
    reconstructed = timing.decode(traces, mode, corner, doc)
    require(formatted(reconstructed) == summary, "different raw timing summary")
    table = Timing(net, sdf, mode)
    conditions = {}
    for view in timing.OBSERVATIONS:
        raw = traces["views"][view]["files"]
        for sign in timing.DIRECTIONS:
            key = view + "-" + sign
            space = Space()
            signals = net.evaluate(space, sign, view == "bypass")
            values = reconstructed[view][sign]
            roots = {}
            lines = []
            terms = {}
            for group, expected in timing.groups():
                report = timing.unpack(raw[group + "_" + sign + ".json"])
                by_end = timing.rows(report, doc["registers"])
                require(set(expected) == set(by_end), "incomplete endpoints")
                for j in expected:
                    source, period, record = by_end[j]
                    item = values[len(lines)]
                    require(
                        item["end"] == j
                        and item["period_fs"] == period
                        and source == 288,
                        "bad path join",
                    )
                    roots[j], hops = net.trace(space, record, j, sign, signals)
                    terms[j] = table.contributions(net, j, hops)
                    line = {
                        "end": j,
                        "fs": period,
                        **space.summarize(roots[j]),
                        "sdf_ps": interval((1, terms[j])),
                    }
                    if j >= 298:
                        require(int(line["robust"]["count"]) == TOTAL, "reference path")
                    lines.append(line)
            sets = subsets(values, doc["methods"])
            joint = {
                k: space.common([roots[i] for i in indices])
                for k, indices in sets.items()
            }
            # Arithmetic and bypass are different choices of the data mux.
            # Save the exact selected timing variables at the most significant
            # bit, only long enough to cancel shared variables when paired.
            result = {
                "rows": lines,
                "selected": sets,
                "joint": joint,
                "taps": compare_taps(
                    [x["fs"] for x in lines[256:]], [terms[j] for j in range(298, 314)]
                ),
                "bit_terms": {j: terms[j] for j in sets["bit31"]},
            }
            conditions[key] = result
            print(
                mode,
                corner,
                key,
                "no robust support",
                sum(row["robust"]["count"] == "0" for row in lines[:256]),
                "joint bit31",
                joint["bit31"]["robust"],
                "tied",
                joint["together"]["robust"]["complement"],
                flush=True,
            )
    pairs = {}
    for sign in timing.DIRECTIONS:
        a = conditions["arithmetic-" + sign]
        b = conditions["bypass-" + sign]
        require(a["taps"] == b["taps"], "taps changed with setting")
        x, y = a.pop("bit_terms"), b.pop("bit_terms")
        pairs[sign] = [
            {
                "end": j,
                "fs": a["rows"][j]["fs"] - b["rows"][j]["fs"],
                "sdf_ps": interval((1, x[j]), (-1, y[j])),
            }
            for j in x
        ]
    return {
        "schema": "sv-carryline-support-1",
        "approved": False,
        "physical": False,
        "layout": mode,
        "corner": corner,
        "questions": stage.PLAN,
        "net_sha256": doc["net_sha256"],
        "summary": digest(summary),
        "sdf": digest(sdf),
        "conditions": conditions,
        "paired_bit31": pairs,
    }


def evaluate(fetch=False, example=False):
    from . import assess

    verify(fetch)
    receipt = json.loads((assess.PANEL / (assess.JOB + ".json")).read_bytes())
    require(
        receipt["pin"]["commit"] == assess.ARCHIVE
        and receipt["pin"]["run"] == assess.RUN
        and receipt["manifest"]["head_sha"] == assess.REVISION,
        "wrong model evidence",
    )
    raw = archives.raw(receipt, assess.JOB, fetch)
    for mode in ["carrysquare"] if example else delivery.RUNS:
        doc, body, _, _, tables = delivery.read(mode, fetch)
        net = Network(body)
        for corner in ["tt"] if example else CORNERS:
            stem = f"{mode}-{corner}"
            packet = json.loads(raw[assess.PREFIX + stem + ".json"])
            original = (assess.PANEL / (stem + ".rpt")).read_bytes()
            require(raw[assess.PREFIX + stem + ".rpt"] == original, "different summary")
            yield stem, model(mode, corner, doc, net, packet, tables[corner], original)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--example", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--out", type=Path, default=OUT)
    options = cli.parse_args()
    options.out.mkdir(parents=True, exist_ok=False)
    try:
        for stem, result in evaluate(options.fetch, options.example):
            with (options.out / (stem + "-support.json")).open("xb") as fp:
                fp.write(formatted(result))
    except Exception as error:
        print("::error title=Carry support::" + " ".join(str(error).split())[-480:])
        raise
