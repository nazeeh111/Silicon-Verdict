"""Select actual printed samples for the reader and the matched-shape paper figure."""

import argparse
import json
from bisect import bisect_left
from decimal import Decimal as D
from fractions import Fraction as F
from itertools import pairwise
from pathlib import Path

from asic.recurrence import archives
from manufacturing.records import digest, require

from .... import integrity, simulator
from ... import followup
from . import experiment as ex
from . import verify

OUT = Path(__file__).resolve().parents[5] / "docs/bit-lab/cell-data.js"
LOCK = "92c7bc1abee408aa37c532154e9f9845dd2b449d70ab548ab08ed9d3fb062512"
INPUT, OUTPUT = 49, 41


def near(times, samples, center, width, count):
    series = []
    # Choose actual rows. Round the displayed timestamps to integer fs
    # and voltages to 1/100000 of supply after selecting the printed samples.
    for i in range(count):
        q = center + width * (D(2 * i) / D(count - 1) - 1)
        j = bisect_left(times, q)
        require(0 < j < len(times), "outside archived record")
        if q - times[j - 1] <= times[j] - q:
            j -= 1
        require(abs(times[j] - q) <= 251, "grid")
        series.append([round(times[j]), round(samples[j] * 10**5)])
    require(all(x[0] < y[0] for x, y in pairwise(series)), "time order")
    return series


def sample(blob, trace, vdd, half, spread):
    text = simulator.unpack(json.loads(blob)["observation"]["trace"])
    require(digest(text.encode()) == trace["printed_sha256"], "unexpected waveform")
    points = [
        (D(t) * 10**15 - ex.ORIGIN, D(a) / vdd, D(b) / vdd)
        for t, a, b in map(str.split, text.splitlines())
    ]
    times, x, y = zip(*points, strict=True)
    return {
        "input": near(times, x, D(0), spread * D("1.6"), INPUT),
        "output": near(times, y, half, spread * D("0.21"), OUTPUT),
    }


def generate(fetch=False):
    doc, report = verify.check()
    receipt = doc["receipt"]
    files = archives.raw(receipt, ex.STAGE, fetch)
    params = verify.control()
    cases = {}
    for name, cfg in sorted(params["cases"].items()):
        row = report["pairs"][name]
        stage = row["half"]
        corner = cfg["view"]
        v, temp = simulator.VIEWS[corner]
        delay = {
            k: F(doc["intervals"][f"shape-{name}-{k}-half"]["interval_fs"])
            for k in ex.SHAPES
        }
        center = round((min(delay.values()) + max(delay.values())) / 2)
        slew = list(map(D, cfg["slews_fs"]))
        spread = max(slew)
        summary = followup.read(cfg["group"])
        traces = [summary["observations"][f"side-{name}-{j}-fine"] for j in (0, 1)]

        def segment(trace):
            return trace["internal"]["segment_fs"]["B1_Y"]

        def destination(trace):
            return trace["summary"]["endpoints"]["29"]["last_delay_fs"]

        examples = {}
        for k in ex.SHAPES:
            tag = f"shape-{name}-{k}-half"
            obs = doc["observations"][tag]
            examples[k] = {
                "delay": round(delay[k]),
                "bracket": obs["delay_interval_fs"],
                **sample(
                    files[integrity.PREFIX + tag + ".json"],
                    obs,
                    D(v),
                    D(center),
                    spread,
                ),
            }
        fx = stage["contrasts_fs"]
        cases[name] = {
            "corner": corner,
            "mv": int(D(v) * 1000),
            "temp": temp,
            "slew": [round(t) for t in slew],
            "center": center,
            "earlier": segment(traces[0]) - segment(traces[1]),
            "destination": destination(traces[0]) - destination(traces[1]),
            "nor": round(F(row["target_fs"])),
            "shape": round(F(fx["shape"])),
            "time": round(F(fx["slew"])),
            "interaction": round(F(fx["interaction"])),
            "change": {
                k: round(delay[a] - delay[b])
                for k, a, b in [
                    ("original", "00", "11"),
                    ("short", "00", "10"),
                    ("long", "01", "11"),
                    ("ramp", "r0", "r1"),
                ]
            },
            "estimates": {
                k: round(F(v["estimate_fs"])) for k, v in stage["predictions"].items()
            },
            "runs": examples,
        }
    return {
        "schema": "sv-cell-reader-1",
        "physical": False,
        "decision": "HOLD",
        "unit": "fs",
        "scale": 100000,
        "source": receipt["pin"]["commit"],
        "results": digest(verify.RESULT.read_bytes()),
        "cases": cases,
    }


def encode(item):
    return (
        "globalThis.SV_CELLS = "
        + json.dumps(item, sort_keys=True, allow_nan=False, separators=(",", ":"))
        + ";\n"
    ).encode("ascii")


def check(raw=False, fetch=False):
    require(not fetch or raw, "use --raw with --fetch")
    buf = OUT.read_bytes()
    require(digest(buf) == LOCK, "different displayed data")
    doc = json.loads(buf.removeprefix(b"globalThis.SV_CELLS = ").removesuffix(b";\n"))
    target, report = verify.check()
    require(
        buf == encode(doc)
        and doc["results"] == digest(verify.RESULT.read_bytes())
        and doc["source"] == target["receipt"]["pin"]["commit"]
        and doc["physical"] is False
        and set(doc["cases"]) == set(report["pairs"]),
        "different circuit evidence",
    )
    for name, item in doc["cases"].items():
        require(set(item["runs"]) == set(ex.SHAPES), "missing factors")
        for key, arm in item["runs"].items():
            archived = target["observations"][f"shape-{name}-{key}-half"]
            require(
                len(arm["input"]) == INPUT
                and len(arm["output"]) == OUTPUT
                and arm["delay"] == archived["delay_fs"]
                and arm["bracket"] == archived["delay_interval_fs"],
                "different isolated result",
            )
    if raw:
        require(encode(generate(fetch)) == buf, "different raw sample selection")
    return doc


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--raw", action="store_true")
    mode.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    opt = parser.parse_args()
    if opt.record:
        result = generate(opt.fetch)
        with OUT.open("xb") as file:
            file.write(encode(result))
    else:
        result = check(opt.raw, opt.fetch)
    print(
        "NOR replay",
        len(result["cases"]),
        "pairs",
        len(result["cases"]) * len(ex.SHAPES) * (INPUT + OUTPUT),
        "samples",
        digest(OUT.read_bytes()),
    )
