"""Recheck each raw serial transcript and evaluate the out-of-domain SAT example."""

import argparse
import json
import re
from functools import cache
from pathlib import Path

from ......check import formatted, need, sha
from ......network import ONE, ZERO
from ... import synthesis
from . import archive, induction
from . import images as im

ROOT = im.HERE / "records"
JOBS = "1f7b1051a53b7e615015f0762c676d406d67a5db8078aa28589c972140b8b744"
SOURCE = "1b755b01bf17e34474cf540d1bcd1ba5c49ae434"
RUN = 51921741322


def assigns(text):
    widths = {
        "CLK": 1,
        "BURST": 1,
        "RX": 1,
        "BTN_N": 1,
        "first": 6,
        "second": 6,
        "left": 533,
        "other": 8,
    }
    values = {}
    for row in text.splitlines():
        cols = row.split()
        if cols and cols[0].startswith("\\") and len(cols) == 4:
            key = cols[0][1:]
            if key not in widths:
                continue
            need(
                key not in values
                and re.fullmatch(r"[01]+", cols[3]) is not None
                and len(cols[3]) == widths[key],
                "bad witness",
            )
            values[key] = int(cols[3], 2)
    need(
        values.keys() == widths.keys() and values["first"] == values["second"] == 0,
        "missing flush input",
    )
    return values


def update(n, inputs):
    @cache
    def read(k):
        if k in inputs:
            return inputs[k]
        if k in ONE | ZERO:
            return int(k in ONE)
        if k in n.alias:
            return read(n.alias[k])
        g = n.gates[k]
        return induction.evaluate(g.tree, {t: read(t) for t in g.inputs})

    return {
        k: (read(r.value) if read(r.reset) else read(r.data))
        if read(r.enable)
        else inputs[k]
        for k, r in n.regs.items()
        if r.clock == "CLK"
    }


def invalid_counterexample(name, tr, text):
    v = assigns(text)
    filt, temp = im.separated(name, tr)
    order = sorted(set(tr.net.regs) - set(temp)) + list(temp)
    left = {k: v["left"] >> i & 1 for i, k in enumerate(order)}
    left.update({k: v[k] for k in ("RX", "CLK", "BURST", "BTN_N")})
    right = {**left, **{k: v["other"] >> i & 1 for i, k in enumerate(temp)}}
    need(
        all(left[k] == x for k, x in im.controls(tr).items())
        and [left[k] for k in filt] == [1, 1, 0],
        "counterexample outside tested relaxation",
    )
    a = update(tr.net, left)
    b = update(tr.net, right)
    changed = sorted(k for k in a if a[k] != b[k])
    need(
        changed and set(changed).isdisjoint(temp),
        "no persistent difference at a receiver edge",
    )
    return changed


def record(name, entry, directory=None):
    raw = (ROOT / (name + ".txt")).read_bytes()
    need(sha(raw) == entry["digest"], "job transcript")
    item = archive.unpack(raw.decode("ascii"))
    counts = archive.verify(name, item)
    tr, _ = im.load(name)
    expected = {
        **im.manifest(),
        "name": name,
        "source": sha(tr.source),
        **induction.prove(name, tr),
    }
    need(
        {k: v for k, v in entry["induction"].items() if k != "verilog"} == expected,
        "independent transition proof",
    )
    outputs = invalid_counterexample(name, tr, item["answers.txt"])
    need(
        counts["pulses"] == 18
        and counts["clocks"] == 37
        and counts["flush"] == 9
        and counts["operand_reads"] == 46,
        "events",
    )
    if directory is not None:
        folder = directory / name
        folder.mkdir()
        for k, v in item.items():
            if k != "proof.log":
                synthesis.put(folder, k, v.encode("ascii"))
        synthesis.put(
            folder,
            "proof.sha256",
            (item["proof.log"] + "  proof.log\n").encode("ascii"),
        )
        synthesis.put(folder, "induction.json", formatted(entry["induction"]))
    return counts["wire"], outputs


def replay(export=None):
    raw = (ROOT / "jobs.json").read_bytes()
    body = json.loads(raw)
    need(
        sha(raw) == JOBS
        and formatted(body) == raw
        and body["source"] == SOURCE
        and body["run"] == RUN
        and set(body["images"]) == set(im.NAMES),
        "job identity",
    )
    if export is not None:
        export.mkdir(exist_ok=False, parents=True)
    words = []
    for name in im.NAMES:
        wire, changed = record(name, body["images"][name], export)
        words.append(wire)
        print(
            name,
            wire,
            "changed receiver bits in the impossible starting state",
            changed,
            flush=True,
        )
    need(words[:2] == words[2:] and words[0] != words[1], "build grouping")
    print(
        "Eight healthy digital runs. Each checked 18 pulses, 37 active receiver edges, nine flushes and 46 receiver operand reads. HOLD."
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--export", type=Path)
    replay(ap.parse_args().export)
