"""Recover exact percent crossings from the archived coupled ngspice traces."""

import argparse
import json
from bisect import bisect_left, bisect_right
from fractions import Fraction as Q
from itertools import pairwise, product
from pathlib import Path

from asic.recurrence import archives
from characterization.sampling import phase, signals
from characterization.transient import integrity, simulator
from characterization.transport import decks as d
from manufacturing.records import digest, formatted, require

HERE = Path(__file__).resolve().parent
OUT = HERE / "records"
FREEZE = "ba8babb8428da4a2af057d2431dd5fdb0b80776a"
PLAN = "0a087faf65c64927b3dc5e008e9d7f1a11c8dc7345e2c34a98cf5af82fced2ed"
PIN = "9b39b88b93bd71dc338a3aabdee100a007bfa084cbd312b095e21ee4df7684be"
LEVELS = range(19, 82)
DIRECTIONS = ("rise", "fall", "rise", "fall")


def keys():
    return product(d.PROGRAMS, d.TRIALS, "dabc")


def interpolate(group, j):
    """Return the instant where a strictly increasing sequence passes j percent."""
    i = bisect_left(group, j, key=lambda z: z[1])
    if group[i][1] == j:
        return group[i][0]
    ta, a = group[i - 1]
    tb, b = group[i]
    return ta + (j - a) * (tb - ta) / (b - a)


def measure(points, prior):
    sig = phase.Signal.read(points)
    require(sig.record() == prior, "original clock comparison")
    dates = [p[0] for p in points]
    stamps = []
    for i, direction in enumerate(DIRECTIONS):
        a, b = (19, 81) if direction == "rise" else (81, 19)
        t, u = sig.roots[a][i], sig.roots[b][i]
        group = [
            (t, a),
            *points[bisect_right(dates, t) : bisect_left(dates, u)],
            (u, b),
        ]
        if a > b:
            group.reverse()
        if not all(x[1] < y[1] for x, y in pairwise(group)):
            return {"veto": f"edge {i} not strictly monotone"}
        times = {v: interpolate(group, v) for v in LEVELS}
        require(
            all(times[v] == sig.roots[v][i] for v in phase.LEVELS),
            "old crossings changed",
        )
        stamps.append([str(1000 * times[v]) for v in LEVELS])
    return {
        "start_fs": str(1000 * sig.start),
        "stop_fs": str(1000 * sig.stop),
        "edges_fs": stamps,
    }


def extract(mode, trial, level, fetch=False):
    receipt, source, hashes = signals.origin(mode, trial, level)
    files = archives.raw(receipt, d.STAGE, fetch)
    prior = json.loads(signals.path(mode, trial, level).read_bytes())
    require(
        prior["receipt"] == digest(formatted(receipt))
        and not prior["physical"]
        and prior["transfer"] == d.LOCK,
        "different transfer",
    )
    answer = {}
    for quality in d.SETTINGS:
        part = prior["records"][quality]
        filename = d.slug(mode, trial, level, quality) + ".json"
        item = source["results"][quality]
        body = files.pop(integrity.PREFIX + filename)
        require(
            hashes[filename] == item["raw_sha256"] == part["waveform"] == digest(body),
            "unbound signal",
        )
        raw = json.loads(body)
        require(
            digest(formatted(raw["columns"])) == item["source"]["columns"],
            "channel order",
        )
        rows = signals.compact(
            simulator.unpack(raw["trace"]), raw["columns"], phase.RAILS
        )
        require(digest(formatted(rows)) == part["slice"], "changed voltage samples")
        result = {
            "voltage_sha256": part["slice"],
            "waveform_sha256": part["waveform"],
            "channels": {},
        }
        for ch in phase.RAILS:
            points = signals.read_signal(rows, ch)
            measured = measure(points, part["channels"][ch]["signal"])
            target = signals.target(ch, level, item["source"]["period_ps"])
            result["channels"][ch] = {**measured, "target_fs": target * 1000}
        answer[quality] = result
        print(filename, "crossings", list(result["channels"]), flush=True)
    return formatted(
        {
            "plan": PLAN,
            "freeze": FREEZE,
            "assignment": mode,
            "input": trial,
            "level": level,
            "settings": answer,
            "physical": False,
            "approved": False,
        }
    )


def path(mode, trial, level):
    return OUT / f"{mode}-{trial}-{level}.json"


def check():
    phase.verify_plan()
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "changed plan")


def read():
    check()
    data = {}
    index = {}
    for key in keys():
        file = path(*key)
        raw = file.read_bytes()
        index[file.name] = digest(raw)
        mode, trial, level = key
        receipt, source, _ = signals.origin(*key)
        old = json.loads(signals.path(*key).read_bytes())
        entry = json.loads(raw)
        require(
            old["receipt"] == digest(formatted(receipt))
            and (entry["assignment"], entry["input"], entry["level"]) == key
            and entry["plan"] == PLAN
            and entry["freeze"] == FREEZE
            and entry["physical"] is entry["approved"] is False
            and set(entry["settings"]) == set(d.SETTINGS),
            "identity",
        )
        for quality, item in entry["settings"].items():
            ref = old["records"][quality]
            prior = source["results"][quality]
            require(
                item["voltage_sha256"] == ref["slice"]
                and item["waveform_sha256"] == ref["waveform"] == prior["raw_sha256"]
                and set(item["channels"]) == set(phase.RAILS),
                "replay input",
            )
            for ch, observation in item["channels"].items():
                require(
                    observation["target_fs"]
                    == 1000 * signals.target(ch, level, prior["source"]["period_ps"]),
                    "target mismatch",
                )
                if "veto" not in observation:
                    rows = observation["edges_fs"]
                    require(
                        len(rows) == 4 and all(len(v) == len(LEVELS) for v in rows),
                        "incomplete calibration",
                    )
                    previous = ref["channels"][ch]["signal"]["crossings"]
                    for j, series in previous.items():
                        require(
                            all(
                                Q(series[i]) * 1000 == Q(times[int(j) - 19])
                                for i, times in enumerate(rows)
                            ),
                            "crossing mismatch",
                        )
                data[mode, trial, level, quality, ch] = observation
    require(len(data) == 64, "channel coverage")
    pin = digest(formatted(index))
    if PIN is not None:
        require(pin == PIN, "changed edge readings")
    return data, pin


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--record", action="store_true")
    p.add_argument("--raw", action="store_true")
    p.add_argument("--level", choices=d.POINTS)
    a = p.parse_args()
    check()
    for key in keys():
        if a.level and key[-1] != a.level:
            continue
        if a.record or a.fetch or a.raw:
            out = path(*key)
            body = extract(*key, a.fetch)
            if a.record:
                require(PIN is None, "closed experiment")
                out.parent.mkdir(exist_ok=True)
                if not out.exists():
                    with out.open("xb") as f:
                        f.write(body)
            require(body == out.read_bytes(), "different raw crossings")
    if not a.level:
        _, pin = read()
        print("EDGE INDEX", pin)


if __name__ == "__main__":
    main()
