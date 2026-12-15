"""Replay pin certificates, with an optional reassembly of the original graphs."""

import argparse
import json
import zlib
from collections import Counter
from fractions import Fraction

from manufacturing.records import digest, formatted, require

from . import network as n

OUTPUT = n.HERE / "report.json"
HASH = "7c5f7bf7b6e3720674fd720b901b6ed10df142826861f34874b52fa59cc74604"


def bounds(row):
    keys = ("rail", "pin", "internal")
    grounded = row["grounded"]
    require(
        set(grounded) == set(keys)
        and all(type(v) is int and v >= 0 for v in grounded.values()),
        "clamp accounting",
    )
    total = sum(grounded.values()) * n.Q**2
    energy, price = row["energy"], row["flow_cost_upper"]
    a, b = row["flux_bounds"]
    require(
        energy >= 0 and price >= 0 and a <= b, "negative energy or incompatible flux"
    )
    left = max(0, a, energy - price)
    right = min(energy, total, b)
    require(row["effective"] == [left, right] and left <= right, "inconsistent proof")
    return total, (left, right)


def delta(before, after):
    a, (x, y) = bounds(before)
    b, (u, v) = bounds(after)
    low, high = u - y, v - x
    category = (
        "gain"
        if low > 0
        else "loss"
        if high < 0
        else "equal"
        if low == high == 0
        else "unresolved"
    )
    return {
        "clamp_change": b - a,
        "effective_change": [low, high],
        "direction": category,
    }


def summarize(systems):
    base = systems["bare"]["tests"]
    out = {}
    for tag in ("filler", "drawing"):
        table = systems[tag]["tests"]
        changes = {key: delta(base[key], table[key]) for key in n.TESTS}
        all_pins = {k: changes[k] for k in n.PINS}
        largest = max(
            all_pins, key=lambda k: max(map(abs, all_pins[k]["effective_change"]))
        )
        flips = [
            k
            for k, v in all_pins.items()
            if (v["clamp_change"] > 0 and v["direction"] == "loss")
            or (v["clamp_change"] < 0 and v["direction"] == "gain")
        ]
        out[tag] = {
            "by_input": changes,
            "opposite": flips,
            "largest_absolute_upper": largest,
            "directions": dict(Counter(v["direction"] for v in all_pins.values())),
            "clamped_sign": dict(
                Counter(
                    "gain"
                    if v["clamp_change"] > 0
                    else "loss"
                    if v["clamp_change"] < 0
                    else "equal"
                    for v in all_pins.values()
                )
            ),
        }
    return out


def stored(tag, record):
    require(
        record["terminals"] == list(n.BOUNDARY)
        and len(n.BOUNDARY) == 45
        and set(record["tests"]) == set(n.TESTS),
        "probe omissions",
    )
    active = record["active"]
    require(
        0 < active < 30000
        and active + len(n.BOUNDARY) + record["isolated"] == record["summary"]["nodes"],
        "node total",
    )
    payload = (n.HERE / (tag + ".bin.z")).read_bytes()
    require(digest(payload) == record["potential_file"], "changed solution bytes")
    decoder = zlib.decompressobj()
    size = 4 * active
    raw = decoder.decompress(payload, 1 + size * len(n.TESTS))
    require(
        decoder.eof
        and not decoder.unused_data
        and not decoder.unconsumed_tail
        and len(raw) == size * len(n.TESTS),
        "voltage length",
    )
    witnesses = {}
    for i, label in enumerate(n.TESTS):
        buf = raw[i * size : (i + 1) * size]
        result = record["tests"][label]
        bounds(result)
        require(digest(buf) == result["potential_sha256"], "changed test vector")
        witnesses[label] = buf
    return witnesses


def verify_raw(tag, view, lines, profile):
    network, details = n.graph(lines, profile)
    require(
        details == view["summary"]
        and network.hash == view["graph"]
        and len(network.active) == view["active"]
        and len(network.isolated) == view["isolated"],
        "wrong terminal network",
    )
    proofs = stored(tag, view)
    for name, drive in n.TESTS.items():
        require(
            view["tests"][name] == network.certify(drive, proofs[name]),
            "Dirichlet certificate failed for " + tag + "/" + name,
        )
    print("PASS", tag, len(proofs), "electrical certificates", flush=True)


def report(systems):
    require(digest((n.HERE / "plan.md").read_bytes()) == n.PLAN, "changed experiment")
    require(set(systems) == set(n.VIEWS), "view inventory")
    for trial in n.audit.PINS:
        origin = n.audit.load(trial, False, False)
        for key, record in systems.items():
            got = record["summary"]
            p = origin["profiles"][key]
            require(
                got["rows"] == p["capacitors"]
                and got["source_rows_sha256"] == p["rows_sha256"]
                and got["zero"] == p["signs"]["zero"]
                and got["positive"] == p["signs"]["positive"]
                and Fraction(got["sum_units"], n.UNIT) == Fraction(*p["sum_ff"]),
                "original quantity mismatch",
            )
    for tag, record in systems.items():
        stored(tag, record)
    return {
        "plan": n.PLAN,
        "source_streams": n.audit.GDS,
        "archives": {k: list(v) for k, v in n.audit.PINS.items()},
        "evidence": "ideal_capacitor_graph",
        "physical": False,
        "approved": False,
        "postfill_timing": False,
        "decision": "HOLD",
        "clamped_denominator_per_ff": n.UNIT,
        "energy_denominator_per_ff": n.DEN,
        "views": systems,
        "comparisons": summarize(systems),
    }


def replay(assemble=False, raw=False, fetch=False):
    if assemble:
        require(raw or fetch, "need original data for issuance")
        views = {
            v: json.loads((n.SCRATCH / (v + ".pending")).read_bytes()) for v in n.VIEWS
        }
    else:
        data = OUTPUT.read_bytes()
        require(digest(data) == HASH, "unsealed report")
        views = json.loads(data)["views"]
    d = report(views)
    if raw or fetch:
        # Rebuild on the second public extraction, using no sparse solver.
        for tag, lines, profile in n.source("repeat", fetch):
            verify_raw(tag, views[tag], lines, profile)
    buf = formatted(d)
    if assemble:
        with OUTPUT.open("xb") as f:
            f.write(buf)
    require(OUTPUT.read_bytes() == buf, "report drift")
    return d


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("assemble", "raw", "fetch"):
        parser.add_argument("--" + flag, action="store_true")
    opts = parser.parse_args()
    doc = replay(opts.assemble, opts.raw, opts.fetch)
    for view, v in doc["comparisons"].items():
        print(
            view,
            v["directions"],
            "opposite",
            v["opposite"],
            "extreme",
            v["largest_absolute_upper"],
        )
        for item in ("clk", "all_ui"):
            r = v["by_input"][item]
            print(
                item,
                r["clamp_change"] / n.DEN,
                "clamped fF",
                [p / n.DEN for p in r["effective_change"]],
                "free fF",
            )
    print(digest(formatted(doc)), "HOLD")
