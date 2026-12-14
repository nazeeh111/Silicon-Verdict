"""Recreate one-way pulse results. Require authenticated input and output grids."""

import argparse
import itertools
import json

from characterization.transient import cone, decisions, integrity, sampling, views
from characterization.transient import simulator as sim
from manufacturing.records import digest, require

from . import audit, cascade, trace

ROOT = trace.HOME / "cascade"
PINS = {
    "ss": (
        "6dcfc090338ca1ef7e2a3f796f90f0e4c4de96ab97c9f9d77a8848d942aeed23",
        "8408a754c00f2acb35b4a51e134cf0ce1797e7bcc072a82889bf666cc534cdac",
    ),
    "ff": (
        "4b25ae3568044df4f7e5af665d201bfae2efb1bed1ccd955d0e06c746e970422",
        "afe2061f67489ba604c32c08196798f0a8c4af1895a3a79fc7558024bcf3f4a4",
    ),
    "tt": (
        "a4f9741f1a593c6721d631cc36754a12a95f54a8dd32a2d4beab02a609c66372",
        "54b0c9c1dc41b9fb3262c6918aa187c59a2cc71429266c70d0e86f47f6826c7a",
    ),
}


def stable(row):
    if not row["qualified"]:
        return "invalid"
    words = tuple(row["observed"][str(k)] for k in (10, 11, 12, 13))
    if any(
        level in ("ambiguous", "invalid")
        for w in words
        for level in (w["low"], w["target"])
    ):
        return "ambiguous"
    if any(w["low"] != "good" for w in words):
        return "mixed"
    good = tuple(int(w["both"]) for w in words)
    return {
        (1, 1, 1, 1): "both",
        (0, 0, 0, 0): "neither",
        (1, 0, 0, 1): "binary",
        (0, 1, 1, 0): "skew",
    }.get(good, "mixed")


def agreement(x, y):
    if any(x[k] != y[k] for k in ("qualified", "observed")):
        return "disagreement"
    a, b = stable(x), stable(y)
    require(a == b, "changed classification")
    return a


def extracted(row):
    return {
        k: row[k]
        for k in (
            "qualified",
            "observed",
            "initial_errors",
            "control_errors",
            "malformed",
            "states",
            "top_ok",
            "window_ps",
            "rail_aj",
        )
    }


def timing(record, bits):
    result = {}
    for bit in bits:
        wave = record["clock"][str(bit) + "_CLK"]
        if wave["ordered"]:
            a, b = wave["rises_fs"][3:]
            c, d = wave["falls_fs"][3:]
            result[str(bit)] = {
                "period_fs": b - a,
                "highs_fs": [c - a, d - b],
                "low_fs": b - c,
            }
    return result


def voltage_plot(rows, cols, meta):
    # Irregular solver steps after an imposed change in slope can be shorter
    # than a femtosecond. Preserve the saved times as integer attoseconds.
    start = meta["first_ps"]
    seg = [r for r in rows if r[0] * 1e12 >= start - 700]
    t = [round((r[0] * 1e12 - start) * 1e6) for r in seg]
    rail = float(sim.VIEWS[meta["corner"]][0])
    plots = {}
    for signal in views.PINS:
        j = cols.index(signal) + 1
        y = [round(r[j] * views.SCALE / rail) for r in seg]
        plots[signal] = views.simplify(t, y)
    return plots


def check_program(raw, cols, meta, period, widths, study):
    """Verify actual analog stimulus after ngspice has read the PWL deck."""
    j = cols.index("clk") + 1
    src = meta["replay_source"]
    if src == "direct":
        return
    rail = float(sim.VIEWS[meta["corner"]][0])
    curve = sim.unpack(study["sources"][src]["voltage_seconds"])
    t0 = sim.crossing(curve, 1, rail / 2)[0]
    x = [((t * 1e12 - t0) + cone.PATIENT, v) for t, v in curve]
    i = 0
    maximum = 0
    count = 0
    for r in raw:
        t = r[0] * 1e12
        if not x[0][0] <= t <= x[-1][0]:
            continue
        while i < len(x) - 2 and t > x[i + 1][0]:
            i += 1
        a, u = x[i]
        b, w = x[i + 1]
        predicted = u + (t - a) * (w - u) / (b - a)
        maximum = max(maximum, abs(predicted - r[j]))
        count += 1
    require(
        count > 800 and maximum < 1e-5, "spice terminal source differs from transfer"
    )
    up = sim.crossing(raw, j, rail / 2)
    down = sim.crossing(raw, j, rail / 2, False)
    require(
        len(up) == len(down) == 5
        and abs(up[4] - up[3] - period) < 0.1
        and all(
            abs(d - u - w) < 0.1
            for u, d, w in zip(up[3:], down[3:], widths, strict=True)
        ),
        "measured source crossing disagreement",
    )


def read(corner, study, reader, create=False):
    stage = "transient-cascade"
    name = corner + "-cascade.json"
    path = ROOT / corner
    pin, graph = PINS.get(corner, ("", ""))
    receipt = path / (stage + ".json")
    require(
        digest(receipt.read_bytes()) == pin or (create and not pin),
        "unbound experiment",
    )
    data, r = trace.archives.read(stage, [name], prefix=integrity.PREFIX, root=path)
    record = data[name]
    files = integrity.bind(r)
    integrity.versions(record["tools"])
    require(
        record["schema"] == "sv-oneway-clock-1"
        and record["corner"] == corner
        and record["prior"] == digest(cascade.PLAN.read_bytes())
        and record["approved"] is record["physical"] is False
        and record["evidence"] == cascade.LABEL
        and record["sources"] == audit.OUTPUT[audit.SOURCES],
        "simulation identity",
    )
    if reader.raw:
        blobs = trace.archives.raw(r, stage, reader.fetch)
    spec = cascade.plan(corner, study)
    expected = {k + "-" + q for k, q in spec}
    rows = record["cases"]
    require(
        rows.keys() == expected
        and set(files)
        == {"pilot.json", name} | {"couple-" + k + ".json" for k in rows},
        "probe inventory",
    )
    results = {}
    computed = {}
    for key, quality in spec:
        code = key + "-" + quality
        fn = "couple-" + code + ".json"
        row = rows[code]
        p, h, source = cascade.target(key, quality, study)
        require(files[fn] == row["raw_sha256"], "waveform mismatch")
        decisions.check_row(row, cone.PATIENT, p, declared_highs=h)
        if reader.raw:
            case = json.loads(blobs[integrity.PREFIX + fn])
            deck, cols, meta = cascade.configure(
                reader.design["capture"], key, quality, study
            )
            wave = integrity.traces(case, cols, deck, meta)
            require(
                dict(cascade.evaluate(wave, cols, meta), raw_sha256=files[fn]) == row,
                "replayed result " + code,
            )
            check_program(wave, cols, meta, p, h, study)
            computed[code] = {
                "sampling": sampling.verify(wave, cols, meta, row),
                "protocol": sampling.PROTOCOL,
                "traces_as": voltage_plot(wave, cols, meta),
                "rows": len(wave),
                "source": files[fn],
                "solver": bool(case.get("solver_messages")),
            }
            print(code, len(wave), stable(row), flush=True)
        results[code] = {
            **extracted(row),
            "period_ps": p,
            "highs_ps": h,
            "program": source or "direct",
            "classification": stable(row),
            "name": fn,
            "source": files[fn],
            "local": timing(row, cone.TARGET),
        }
    chart = path / "display.json"
    if create and not chart.exists():
        require(reader.raw, "first display needs all raw traces")
        with chart.open("xb") as f:
            f.write(views.encode(computed))
    encoded = chart.read_bytes()
    require(digest(encoded) == graph or (create and not graph), "display changed")
    if reader.raw:
        require(views.encode(computed) == encoded, "plot or solver evidence")
    stored = json.loads(encoded)
    require(stored.keys() == expected, "display substitution")
    for key, item in stored.items():
        target = results[key]
        require(
            item["source"] == target["source"]
            and item["protocol"] == sampling.PROTOCOL
            and item["sampling"]["checked"] + item["sampling"]["unavailable"] == 144
            and item["traces_as"].keys() == set(views.PINS),
            "wrong voltage series",
        )
        for points in item["traces_as"].values():
            require(
                -700000000 <= points[0][0] < -680000000
                and abs(points[-1][0] - (target["period_ps"] + 3500) * 1e6) < 10
                and all(a[0] < b[0] for a, b in itertools.pairwise(points)),
                "changed time scale",
            )
        target.update(item)
    checks = {
        k: agreement(rows[k + "-base"], rows[k + "-fine"])
        for k, q in spec
        if q == "base"
    }
    require(
        record["outcomes"] == checks == cascade.summarize(rows), "changed pair verdict"
    )
    if create:
        print("Pin", corner, digest(receipt.read_bytes()), digest(encoded))
    supported = {}
    for k, value in checks.items():
        valid = all(
            results[k + "-" + q]["sampling"]["stable"] for q in ("base", "fine")
        )
        supported[k] = (
            value
            if valid and value not in ("invalid", "disagreement", "ambiguous")
            else "withheld"
        )
    return {
        "trials": results,
        "run": r["pin"],
        "outcomes": checks,
        "supported": supported,
    }


def inspect(corners=None, raw=False, fetch=False, create=False):
    reader = integrity.Replay(raw, fetch)
    inputs = audit.load()
    answer = {k: read(k, inputs, reader, create) for k in (corners or PINS)}
    require(
        answer and len({r["run"]["run"] for r in answer.values()}) == len(answer),
        "no valid panels or duplicate runs",
    )
    return answer


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--create", action="store_true")
    p.add_argument("--corner", choices=sim.VIEWS, action="append")
    args = p.parse_args()
    answer = inspect(
        args.corner, args.raw or args.fetch or args.create, args.fetch, args.create
    )
    for k, r in answer.items():
        print(k, r["outcomes"], sum(x["rows"] for x in r["trials"].values()))
