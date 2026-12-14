"""Replay raw OpenSTA comparisons in both directions and keep all eight trials."""

import argparse
import gzip
import json
from collections import Counter
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from manufacturing.records import digest, formatted, require

from .. import receipts
from . import inventory as inv
from . import model, replay

HERE = model.ROOT
# Digest of the entire local gate rehearsal including the Tcl assignment table.
GATES = {
    "calibration": "50bdaab9203c342e52bd81e0029d8305e0b2b43696873a48b43aff4714031e7c",
    "later": "ebe3d5ce04acfdb0429c2ab1320de969617e5671db30093119d269bbbc591da7",
}
ALLOWANCE = 250_000
PERIOD = 20_000_000
RESERVE = 1_000


def fs(x):
    require(type(x) in (Decimal, int) and Decimal(x).is_finite(), "invalid time")
    z = Decimal(x) * 10**15
    require(abs(z) < 2 * PERIOD, "time outside experiment")
    return z


def report(text, desc, mode):
    document = json.loads(text, parse_float=Decimal)
    require(
        mode in ("max", "min")
        and set(document) == {"checks"}
        and isinstance(document["checks"], list),
        "unknown timing result",
    )
    if not document["checks"]:
        return {"status": "missing"}
    (row,) = document["checks"]
    require(
        row["type"] == "check"
        and row["path_type"] == mode
        and row["source_clock"] == row["target_clock"] == row["path_group"] == "clk"
        and row["source_clock_edge"] == row["target_clock_edge"] == "rise"
        and not set(row).intersection(
            {"multi_cycle_path", "path_margin", "path_delay"}
        ),
        "not a single-cycle register check",
    )
    actual = [(p["pin"], p["sv_transition"]) for p in row["source_path"]]
    expected = []
    for _, b, start, end in desc["path"]:
        sign = "^" if b == 0 else "v"
        expected.extend([(start, sign), (end, sign)])
    if (
        actual != expected
        or row["startpoint"] != desc["launch_q"]
        or row["endpoint"] != desc["capture_d"]
    ):
        return {"status": "divergent"}
    for key, point in (
        ("source_clock_path", "startpoint"),
        ("target_clock_path", "endpoint"),
    ):
        path = row[key]
        require(
            len(path) > 1
            and path[0]["pin"] == "clk"
            and fs(path[0]["arrival"]) == 0
            and path[-1]["pin"] == row[point].rsplit("/", 1)[0] + "/CLK"
            and all(p["sv_transition"] == "^" for p in path),
            "unmatched clock",
        )
    arrival = fs(row["data_arrival_time"])
    insertion = fs(row["target_clock_path"][-1]["arrival"])
    slack = fs(row["slack"])
    margin = fs(row["margin"])
    correction = fs(row["crpr"])
    need = fs(row["required_time"])
    require(
        abs(arrival - fs(row["source_path"][-1]["arrival"])) < 10,
        "inconsistent data arrival",
    )
    if mode == "max":
        calculated = insertion + PERIOD - ALLOWANCE + correction - margin
        expected_slack = need - arrival
        bound = max(PERIOD - slack - ALLOWANCE, arrival - insertion + margin)
        n = int(bound.to_integral_value(rounding=ROUND_CEILING)) + RESERVE
    else:
        calculated = insertion + ALLOWANCE + correction + margin
        expected_slack = arrival - need
        bound = min(slack + ALLOWANCE, arrival - insertion - max(0, margin))
        n = int(bound.to_integral_value(rounding=ROUND_FLOOR)) - RESERVE
    require(
        abs(expected_slack - slack) < 10 and abs(calculated - need) < 10,
        "slack or capture mismatch",
    )
    require(0 < n < PERIOD, "endpoint limit outside experiment")
    return {"status": "exact", "limit_fs": n}


def read(name, plan, index, net):
    meta = receipts.read(index, HERE / (name + "-timing.json"), name + "-timing.json")
    path = name + "-paths.json"
    with gzip.open(HERE / (path + ".gz")) as f:
        raw = f.read(32_000_000)
    require(digest(raw) == index.pop("audit/" + path), "raw timing receipt")
    return checked_reports(name, plan, net, meta, raw, GATES[name], inv.LOCK)


def checked_reports(name, plan, net, meta, raw, gates_sha256, lock):
    """Require the exact signed path set and separately pinned gate rehearsal."""
    rows = json.loads(raw)
    scenes, links, queries = replay.requests(plan)
    summary = meta.pop("results")
    gate = meta["gate"]
    require(
        digest(formatted(meta)) == gates_sha256
        and meta["label"] == name
        and meta["physical"] is meta["approved"] is False
        and meta["lock"] == lock
        and meta["links"] == links
        and gate["netlist_sha256"] == net
        and gate["claims"] == sum(map(len, scenes.values()))
        and gate["value_checks"] == 48 * len(scenes)
        and gate["deliberate_polarity_fault"] == "detected",
        "different gate run or prediction",
    )
    require(set(rows) == set(summary) == set(queries), "wrong query set")
    values = {}
    for k, (desc, script, c) in queries.items():
        mode = "max" if " -path_delay max " in script else "min"
        require(
            script.count(" -path_delay " + mode + " ") == 1
            and digest(script.encode()) == k,
            "command",
        )
        result = report(rows[k], desc, mode)
        require(
            summary[k]
            == {
                "corner": c,
                "sha256": digest(rows[k].encode()),
                "type": mode,
                "status": result["status"],
            },
            "report identity",
        )
        values[k] = result
    stats = Counter(q["status"] for q in values.values())
    print(name, len(links), "pairs", len(values), "queries", dict(stats), flush=True)
    pairs = {}
    for label, keys in links.items():
        low, high = (values[keys[m]] for m in ("min", "max"))
        pairs[label] = (
            [low["limit_fs"], high["limit_fs"]]
            if low["status"] == high["status"] == "exact"
            else None
        )
    return pairs, {
        "pairs": len(pairs),
        "queries": len(values),
        "status": dict(stats),
        "gate": gate,
    }


def trial(layout, key, method, choice, pairs):
    comp = layout["comparisons"][key]
    pred = comp["evaluations"][method]
    order = pred["order"]
    floor = layout["duty_floor_fs"]
    hold = layout["hold_fs"]
    output = {
        "order": order,
        "input": [choice[k] for k in ("initial", "flipped", "output")],
        "sdf": pred["forecast"],
        "sta": None,
        "joint": None,
        "limits_fs": None,
    }
    second = {}
    for c in model.base.CORNERS:
        prefix = f"{key}/{method}/{c}/"
        names = {k[len(prefix) :]: v for k, v in pairs.items() if k.startswith(prefix)}
        arithmetic = [names.pop(str(i)) for i in comp["lanes"]]
        require(
            len(names) == len(choice["control_paths"]) >= 3, "missing control cluster"
        )
        if None in arithmetic or None in names.values():
            return output
        upper = max(h for a, h in names.values())
        second[c] = arithmetic + [[upper, upper]]
    output["limits_fs"] = second
    for k, v in (("sta", [second]), ("joint", [pred["sdf"], second])):
        stats = inv.compare(v, floor, hold, order)
        require(
            model.record(v, floor, hold, order) == stats,
            "timing implementations disagree",
        )
        output[k] = stats
    for g in ("0", "250"):
        for r, info in output["joint"][g]["uncertainty"].items():
            if info["passes"]:
                require(
                    all(
                        output[name][g]["uncertainty"][r]["passes"]
                        for name in ("sdf", "sta")
                    ),
                    "joint decision contradicts single model",
                )
    return output


def analyze(raw=False, fetch=False):
    selected, plans, ref = inv.validate(raw=raw, fetch=fetch)
    index = receipts.sources("stored", raw, fetch)
    runs = {}
    tests = {}
    counts = Counter()
    for name, plan in plans.items():
        points, runs[name] = read(name, plan, index, ref[name]["netlist_sha256"])
        layout = selected[name]
        for case, record in plan["comparisons"].items():
            counts.update(layout["comparisons"][case]["population"]["totals"])
            tests[case] = {
                k: trial(layout, case, k, record["chosen"][k], points)
                for k in inv.METHODS
            }
    require(not index and len(tests) == 8, "unclaimed file or dropped trial")
    overall = {}
    for method in inv.METHODS:
        row = [v[method] for v in tests.values()]
        stats = {"planned": len(row), "usable": sum(x["sta"] is not None for x in row)}
        for view in ("sdf", "sta", "joint"):
            stats[view] = {
                g: {
                    r: sum(
                        x[view][g]["uncertainty"][r]["passes"] for x in row if x[view]
                    )
                    for r in ("0", "25", "50")
                }
                for g in ("0", "250")
            }
        print(
            method,
            stats["usable"],
            *(stats[v]["0"]["25"] for v in ("sdf", "sta", "joint")),
            stats["joint"]["250"]["25"],
        )
        overall[method] = stats
    return {
        "forecast": inv.LOCK,
        "counts": dict(counts),
        "runs": runs,
        "probes": tests,
        "summary": overall,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    opts = cli.parse_args()
    data = formatted(analyze(opts.raw, opts.fetch))
    path = HERE / "result.json"
    if opts.write:
        with path.open("xb") as f:
            f.write(data)
    require(data == path.read_bytes(), "changed historical verdict")
