"""Small waveform views from the full archived grids. Never used for scoring."""

import json
from bisect import bisect_left

from manufacturing.records import digest, formatted, require

from . import cone, propagation, simulator
from .integrity import HOME, PREFIX, archives, traces

OUT = HOME / "preload.json"
# Nominal grid points are for display only. Retain the actual sample times.
START = 2750  # absolute, 250 ps before preload command
STOP = 1650
STRIDE = 25


def downsample(data, idx, v, center):
    t = [row[0] * 1e12 for row in data]
    points = []
    for x in range(START - center, STOP + 1, STRIDE):
        j = bisect_left(t, center + x)
        i = min([j - 1, j], key=lambda k: abs(t[k] - center - x))
        require(0 <= i < len(t) and abs(t[i] - center - x) < 10, "incomplete window")
        sample = data[i]
        points.append(
            [round((t[i] - center) * 1000), *[round(1000 * sample[k] / v) for k in idx]]
        )
    return points


def report(raw, data, cols, meta):
    v = float(simulator.VIEWS[meta["corner"]][0])
    launch = meta.get("first_ps", cone.FIRST)
    start = cone.preparation(launch)[0][1]
    result = {}
    for bit in cone.TARGET:
        ck, d, q = [cols.index(str(bit) + "_" + k) + 1 for k in ("CLK", "D", "Q")]
        (clk,) = cone.edges(data, ck, v, True, start - 250, start + 1500)
        # Retain every rise, including an early glitch. Avoid assuming that a
        # threshold crossing alone establishes capture.
        up = cone.edges(data, d, v, True, 2950, start + 1500)
        down = cone.edges(data, d, v, False, 2950, start + 1500)
        value = cone.level(data, q, v, launch - 400)
        result[str(bit // 8)] = {
            "local_clock_fs": round(clk * 1000),
            "d_rises_fs": [round(s * 1000) for s in up],
            "d_falls_fs": [round(s * 1000) for s in down],
            "lead_fs": round((clk - up[-1]) * 1000) if up else None,
            "stored": value,
            "samples": downsample(data, (ck, d, q), v, start),
        }
    return {
        "load_ps": start,
        "launch_ps": launch,
        "preload_check_ps": launch - 400,
        "lanes": result,
        "input_sha256": raw["input_sha256"],
        "sample_sha256": raw["trace"]["sha256"],
        "source_sha256": digest(formatted(raw)),
    }


def build(observations):
    return {
        "schema": "sv5-load-voltages-1",
        "scope": "8-state closure at 50 ps input ramp",
        "evidence": "reduced_circuit_simulation",
        "physical": False,
        "approved": False,
        "units": [
            "time_from_macro_load_fs",
            "clock_per_mille",
            "d_per_mille",
            "q_per_mille",
        ],
        "rows": observations,
    }


def observer(out):
    def receive(tag, case, data, cols, meta):
        if "/" not in tag and tag.endswith("-base"):
            require(tag not in out, "repeated waveform")
            out[tag] = report(case, data, cols, meta)

    return receive


def regenerate(fetch=False):
    out = {}
    put = observer(out)
    for v in simulator.VIEWS:
        for late in (False, True):
            root = HOME / (v + "-load" if late else v)
            stage = "transient-load" if late else "transient-settle"
            _, r = archives.read(stage, ["assessment.json"], root=root, prefix=PREFIX)
            raw = archives.raw(r, stage, fetch)
            for name in ["patient"] if late else ["original", "extended"]:
                tag = f"{name}-{v}-base"
                case = json.loads(raw[PREFIX + tag + ".json"])
                put(tag, case, traces(case), case["columns"], case["network"])
    return build(out)


def check(data):
    require(
        data == build(data["rows"])
        and set(data["rows"])
        == {
            f"{name}-{v}-base"
            for v in simulator.VIEWS
            for name in propagation.PREPARATIONS
        },
        "display coverage or scope",
    )
    for key, r in data["rows"].items():
        name, v, _ = key.split("-")
        view = HOME / (v + "-load" if name == "patient" else v)
        assessed = json.loads((view / "assessment.json").read_bytes())["conditions"][
            key
        ]
        launch = propagation.PREPARATIONS[name]
        start = cone.preparation(launch)[0][1]
        require(
            (r["launch_ps"], r["load_ps"], r["preload_check_ps"])
            == (launch, start, launch - 400)
            and set(r["lanes"]) == set(propagation.LANES)
            and r["source_sha256"] == assessed["raw_sha256"],
            "display provenance",
        )
        for k, lane in r["lanes"].items():
            check = assessed["checks"][str(launch - 400)][str(8 * int(k) + 1) + "_Q"]
            require(lane["stored"] == check[1], "preload disagrees")
            t = lane["d_rises_fs"]
            meaningful = (lane["local_clock_fs"] - t[-1]) if t else None
            require(
                (meaningful is None and lane["lead_fs"] is None)
                or (meaningful is not None and abs(meaningful - lane["lead_fs"]) <= 1),
                "lead time",
            )
            expected = list(range(START - start, STOP + 1, STRIDE))
            require(
                len(lane["samples"]) == len(expected)
                and all(
                    len(a) == 4
                    and all(type(z) is int for z in a)
                    and abs(a[0] - x * 1000) < 10000
                    for a, x in zip(lane["samples"], expected, strict=True)
                ),
                "display data",
            )
    return {
        k: [v["lanes"][i]["stored"] for i in sorted(propagation.LANES)]
        for k, v in data["rows"].items()
    }


def encoded(data):
    """Keep each display case on a separate line."""
    check(data)
    rows = []
    for key, report in sorted(data["rows"].items()):
        rows.append(
            json.dumps(key)
            + ":"
            + json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
        )
    head = {k: v for k, v in data.items() if k != "rows"}
    text = (
        json.dumps(head, sort_keys=True, indent=2).removesuffix("\n}")
        + ',\n  "rows": {\n    '
        + ",\n    ".join(rows)
        + "\n  }\n}\n"
    )
    require(json.loads(text) == data, "signal serialization")
    return text.encode()
