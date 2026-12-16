"""Recompute and score the registered one-tile timing forecasts.

The logic witness, slowest-copy setup and controller are different estimands.
Do not infer a measured limit or a probability from a timing path.
"""

import argparse
import json
from decimal import Decimal
from itertools import combinations

from asic.accumulator import devices
from asic.accumulator.study import unpack
from asic.recurrence import archives, gates
from characterization.library import FIVE
from characterization.toggle.run import library
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import chains as c
from . import delivery
from . import stage as s
from . import timing as t

PINS = {
    "four": "0db735e2e0c39d07bc17cadda70d445284504b51ea2316da0a70eb0971047a55",
    "exchange4": "94a8f81d7887c1ebbe664da3e4adda6e5dbfd1f5bdb73bbcb25e718ad0549f93",
}
HEAD = "64a111617bb4743bb92754367b778aecf800d7ac"
FILE = c.ROOT / "outcome.json"
PIN = "ecba27246e96ea1f6d4554d6f8b8f7260710d81d07a31aa35df4bdae3d40303d"
# Fixed before the new layouts. Signed and Binary are the directional predictions.
LOCAL = (("signed", "direct"), ("binary", "skew"))


def fs(item, field="arrival"):
    return Decimal(item[field]) * 10**15


def arithmetic(item, kind):
    """Recalculate both clock and data sides without using reported slack for ranking.

    JSON has separate finite-precision clock components. Require consistency to
    5 fs on each relation. The declared score still uses the tool's printed slack.
    """
    setup = kind == "max"
    q, d = item["startpoint"], item["endpoint"]
    for side, pin in (("source", q), ("target", d)):
        edge = item[side + "_clock_path"][-1]
        require(
            item[side + "_clock"] == "clk"
            and item[side + "_clock_edge"] == "rise"
            and edge["pin"] == pin[:-2] + "/CLK"
            and edge["sv_transition"] == "^",
            "wrong clock or capture",
        )
    capture = fs(item["target_clock_path"][-1])
    adjustment = 250_000 + fs(item, "margin")
    # OpenSTA includes the sign in crpr. The hold correction is negative.
    required = (
        capture + fs(item, "crpr") + (t.PERIOD - adjustment if setup else adjustment)
    )
    source = item["source_path"]
    require(
        source[0]["pin"] == q
        and source[-1]["pin"] == d
        and fs(source[-1]) == fs(item, "data_arrival_time")
        and item["path_type"] == kind,
        "inconsistent data path",
    )
    slack = (required - fs(source[-1])) * (1 if setup else -1)
    error = abs(slack - fs(item, "slack"))
    require(
        max(error, abs(required - fs(item, "required_time"))) <= 5,
        "timing arithmetic differs by more than 5 fs",
    )
    return error, t.PERIOD - slack if setup else slack


def recalculate(reports, answers, index):
    total = 0
    largest = Decimal(0)
    for k, files in reports["held"].items():
        target = answers["static"][k]
        for name, expected in target["registers"].items():
            kind = name.split("_")[1]
            checks = json.loads(files[name + ".json"], parse_float=Decimal)["checks"]
            by_lane = {}
            for item in checks:
                error, bound = arithmetic(item, kind)
                largest = max(largest, error)
                total += 1
                end = index[item["endpoint"][:-2]]
                require(
                    abs(bound - expected[str(end)]["fs"]) <= 6,
                    "different printed period",
                )
                lane = str(end // 8)
                by_lane[lane] = max(by_lane.get(lane, Decimal("-Infinity")), bound)
            if name == "held_max":
                require(
                    by_lane.keys() == target["bank_fs"].keys()
                    and all(
                        abs(v - target["bank_fs"][lane]) <= 6
                        for lane, v in by_lane.items()
                    ),
                    "independent period reconstruction",
                )
    for uid, body in reports["directed"].items():
        checks = json.loads(body, parse_float=Decimal)["checks"]
        if answers["directed"][uid]["status"] == "exact":
            (item,) = checks
            error, period = arithmetic(item, "max")
            largest = max(largest, error)
            total += 1
            require(
                abs(period - answers["directed"][uid]["required_fs"]) <= 6,
                "directed period",
            )
    return {"paths": total, "max_residual_attoseconds": round(largest * 1000)}


def proof_and_gates(data, graph):
    c.check_proof(data["proof"], graph["net"])
    args, kw = c.arguments(graph)
    testbench, counts = gates.build(*args, **kw)
    expected = dict(
        **counts,
        netlist=graph["net"],
        testbench=digest(testbench.encode()),
        device_tested=False,
        evidence="functional_gate_simulation",
        mutations={
            "bad_data": "direction mismatch snapshot 1",
            "extra_pulse": "sel=0f expected=a3 actual=a7",
        },
    )
    require(
        expected == data["gates"]
        and data["masks"]
        == {"checks": 100864, "guards": 37, "trials": 788, "wrong_controls": [1, 2, 3]},
        "failed or missing logic control",
    )


def evidence(mode, raw=False, fetch=False):
    job = t.JOBS[mode]
    folder = c.ROOT / mode
    record = mode + ".json"
    require(digest((folder / (job + ".json")).read_bytes()) == PINS[mode], "run pin")
    rows, receipt = archives.read(
        job, [record], root=folder, prefix="audit/fourway/reports/"
    )
    require(
        receipt["manifest"]["head_sha"] == HEAD
        and list(receipt["manifest"]["files"]) == ["audit/fourway/reports/" + record],
        "run scope",
    )
    data = rows[record]
    graph = c.read(mode)
    devices.audit(mode)
    opens = json.loads((delivery.DEVICES / record).read_bytes())["opens"]
    require(
        data["schema"] == "sv-four-timing-1"
        and data["evidence"] == "asic_timing_and_logic"
        and data["mode"] == mode
        and data["physical"] is data["approved"] is False
        and data["source"]
        == digest((delivery.PINS / (mode + "-report.json")).read_bytes())
        and data["chains"] == digest(formatted(graph))
        and data["controls"] == opens
        and data["plan"] == s.PLAN
        and data["libraries"]
        == {k: FIVE["files"]["lib/" + library(k).name] for k in CORNERS},
        "source or evidence drift",
    )
    if raw or fetch:
        archives.raw(receipt, job, fetch)
        source = delivery.record(mode, fetch)
        require(
            t.pins(source[1]) == data["state"]
            and formatted(c.census(mode, source)) == formatted(graph),
            "layout or path change",
        )
    proof_and_gates(data, graph)
    reports = unpack(data["responses"])
    actual = t.timing(data["state"], graph, opens, reports)
    require(formatted(actual) == formatted(data["answers"]), "edited answers")
    delta = recalculate(reports, actual, data["state"])
    return graph, data, delta


def sign(margin):
    return None if margin is None else (margin > 0) - (margin < 0)


def local_pairs(mode, periods, faster, slower, ceiling):
    """Pair the two neighboring copies on the same side of each ABBA block."""
    assignment = {i: s.METHODS[j] for i, j in s.positions(mode).items()}
    pr = []
    for i in range(6, 14, 2):
        a, b = (i, i + 1) if assignment[i] == faster else (i + 1, i)
        if (assignment[a], assignment[b]) != (faster, slower):
            continue
        x, y = periods.get(a), periods.get(b)
        gap = None if x is None or y is None else y - x
        clearance = None if gap is None else min(x, y) - ceiling
        pr.append(
            {
                "lanes": [a, b],
                "margin_fs": gap,
                "control_fs": clearance,
                "sign": sign(gap),
                "separated": gap is not None
                and abs(gap) > c.SCREEN
                and clearance > c.SCREEN,
            }
        )
    require(len(pr) == 2, "unknown pair")
    return pr


def paired(mode, costs, faster, slower, ceiling):
    pairs = local_pairs(mode, costs, faster, slower, ceiling)
    complete = all(p["sign"] is not None for p in pairs)
    success = complete and all(p["sign"] == 1 for p in pairs)
    opposite = complete and all(p["sign"] == -1 for p in pairs)
    return {
        "prediction": faster,
        "other": slower,
        "pairs": pairs,
        "complete": complete,
        "confirmed": success,
        "opposite": opposite,
        "cleared": (success or opposite) and all(p["separated"] for p in pairs),
    }


def rank(mode, costs, ceiling):
    names = s.METHODS
    require(
        set(costs) == set(c.LANES)
        and all(type(q) is int and q > 0 for q in costs.values())
        and type(ceiling) is int
        and ceiling > 0,
        "incomplete assignment",
    )
    groups = {
        k: [i for i, j in s.positions(mode).items() if names[j] == k] for k in names
    }
    worst = {k: max(costs[i] for i in lanes) for k, lanes in groups.items()}
    best = min(worst.values())
    winners = sorted(k for k in names if worst[k] == best)
    gap = sorted(worst.values())[1] - best
    all_pairs = {}
    for x, y in combinations(names, 2):
        delta = worst[y] - worst[x]
        all_pairs[x + "-" + y] = {
            "x": x,
            "y": y,
            "margin_fs": delta,
            "sign": sign(delta),
            "separated": abs(delta) > c.SCREEN
            and min(worst[x], worst[y]) - ceiling > c.SCREEN,
        }
    return {
        "lanes_fs": {str(k): v for k, v in costs.items()},
        "groups": groups,
        "ceiling_fs": ceiling,
        "worst_fs": worst,
        "winners": winners,
        "regret_fs": {k: v - best for k, v in worst.items()},
        "lead_fs": gap,
        "control_fs": best - ceiling,
        "isolated_win": winners == ["skew"],
        "predicted_win": winners == ["binary"],
        "clear": gap > c.SCREEN and best - ceiling > c.SCREEN,
        "orders": all_pairs,
        "local": {x: paired(mode, costs, x, y, ceiling) for x, y in LOCAL},
    }


def score(mode, graph, data, delta):
    static = {}
    directed = {}
    answers = data["answers"]
    first, *draws = graph["trials"]
    require(
        first["name"] == "target"
        and first["states"] == [2, 3, 28]
        and first["a"] == 205,
        "stimulus",
    )
    for k in CORNERS:
        corner = answers["static"][k]
        require(
            corner["coverage"]
            == {"reg_max": 124, "reg_min": 124, "held_min": 107, "held_max": 107},
            "endpoint coverage",
        )
        lanes = {i: corner["bank_fs"][str(i)] for i in c.LANES}
        control = corner["ceiling_fs"]
        static[k] = rank(mode, lanes, control)
        selected = {
            i: answers["directed"].get(f"target-{k}-{i}", {"status": "unsupported"})
            for i in c.LANES
        }
        hits = {
            i: x["required_fs"] for i, x in selected.items() if x["status"] == "exact"
        }
        test = paired(mode, hits, "skew", "binary", control)
        directed[k] = dict(
            **test,
            exact=len(hits),
            period_fs={str(i): x for i, x in hits.items()},
            omitted={str(i): x["status"] for i, x in selected.items() if i not in hits},
            all_eight=set(hits) == set(c.LANES),
            ceiling_fs=control,
        )
    vote = all(
        x["all_eight"] and x["cleared"] and x["confirmed"] for x in directed.values()
    )
    return {
        "run": PINS[mode],
        "net": graph["net"],
        "gds": graph["gds"],
        "common": graph["common_by_bit"],
        "draw_n": len(draws),
        "draw_eligible": sum(q["input_eligible"] for q in draws),
        "draw_support": sum(len(q["paths"]) == 8 for q in draws),
        "reconstruction": delta,
        "gates": data["gates"],
        "masks": data["masks"],
        "static": static,
        "directed": directed,
        "directed_transfer": vote,
    }


def crosscheck(primary, exchanged):
    require(primary["orders"].keys() == exchanged["orders"].keys(), "different methods")
    changed = []
    clear = []
    ties = []
    for key, x in primary["orders"].items():
        y = exchanged["orders"][key]
        if x["sign"] * y["sign"] < 0:
            changed.append(key)
            if x["separated"] and y["separated"]:
                clear.append(key)
        elif not x["sign"] or not y["sign"]:
            ties.append(key)
    return {
        "changed": sorted(changed),
        "survive_25ps": sorted(clear),
        "includes_tie": sorted(ties),
        "total": len(primary["orders"]),
    }


def calculate(raw=False, fetch=False):
    c.original(raw=raw, fetch=fetch)
    results = {mode: score(mode, *evidence(mode, raw, fetch)) for mode in c.PAIRS}
    changes = {
        k: crosscheck(*(r["static"][k] for r in results.values())) for k in CORNERS
    }
    return {
        "schema": "sv-four-outcome-1",
        "evidence": "asic_timing_and_logic",
        "physical": False,
        "approved": False,
        "plan": s.PLAN,
        "run_source": HEAD,
        "uncertainty_fs": 250000,
        "sensitivity_per_score_fs": c.SCREEN // 2,
        "forecast": "binary",
        "isolated": "skew",
        "layouts": results,
        "exchanges": changes,
    }


def read():
    body = FILE.read_bytes()
    x = json.loads(body)
    require(
        digest(body) == PIN
        and x["plan"] == s.PLAN
        and x["run_source"] == HEAD
        and x["physical"] is x["approved"] is False,
        "not the sealed result",
    )
    return x


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    if a.record:
        require(PIN is None and (a.raw or a.fetch), "new result requires the layouts")
    result = calculate(a.raw, a.fetch)
    delivery.save(FILE, formatted(result), a.record)
    if not a.record:
        require(read() == result, "unsealed outcome")
    for corner, row in result["exchanges"].items():
        print(corner, row)
        for mode, layout in result["layouts"].items():
            x = layout["static"][corner]
            print(mode, x["winners"], x["regret_fs"], x["control_fs"])
            print(layout["directed"][corner]["pairs"])
    print(digest(FILE.read_bytes()), "Model only. No die or board result.")


if __name__ == "__main__":
    main()
