"""Separate worst endpoints, jointly activatable paths and copy or control failures."""

from itertools import product

from asic.deployment.conditional import inspect
from asic.product.conditioned import command
from manufacturing.comparison import CORNERS

from . import design as d
from .design import digest, require

PAIRS = ("product", "filter")
EXPECTED = {"worst": {"product": 0, "filter": 1}, "target": {"product": 1, "filter": 0}}
GAP = 50000


def organize(mode, kind):
    first = 0 if kind == "product" else 2
    require(mode in d.MODES and kind in PAIRS, "unknown pairing")
    return [
        [i for i, n in enumerate(d.ORDER[mode]) if n == first + offset]
        for offset in (0, 1)
    ]


def comparison(values, control, prediction):
    require(
        len(values) == 2
        and all(len(pair) == 2 for pair in values)
        and all(type(t) is int and t > 0 for pair in values for t in pair)
        and type(control) is int
        and control > 0,
        "two complete replica pairs required",
    )
    a, b = values
    x, y = max(a), max(b)
    diff = x - y
    sign = 1 if diff > 0 else 0 if diff < 0 else None
    differences = [x - y for x, y in zip(a, b, strict=True)]
    complete = [x - y for x, y in product(a, b)]
    method = sign if prediction is None else prediction
    orientation = 1 if method == 1 else -1
    lower = min(orientation * t for t in differences)
    all_gaps = min(orientation * t for t in complete)
    overhead = min(*a, *b) - control
    penalty = (
        max(0, (-1 if prediction == 1 else 1) * diff)
        if prediction is not None
        else None
    )
    return {
        "copies_fs": values,
        "worst_fs": [x, y],
        "first_minus_second_fs": diff,
        "winner": sign,
        "prediction": prediction,
        "excess_fs": penalty,
        "paired_differences_fs": differences,
        "all_differences_fs": complete,
        "control_fs": control,
        "headroom_fs": overhead,
        "paired_lower_fs": lower,
        "all_lower_fs": all_gaps,
        "clear_worst": min(abs(diff), overhead) > GAP,
        "clear_paired": min(lower, overhead) > GAP,
        "clear_all": min(all_gaps, overhead) > GAP,
        "agrees": None if prediction is None else sign == prediction,
    }


def directed(path, corner, operand):
    require(0 <= operand < 256, "stationary filter input")
    original = command(path, corner)
    pattern = "set_case_analysis 1 [get_ports {ui_in*}]"
    require(original.count(pattern) == 1, "clock assumptions changed")
    settings = "\n".join(
        f"set_case_analysis {(operand >> i) & 1} [get_ports {{ui_in[{i}]}}]"
        for i in range(8)
    )
    return original.replace(pattern, settings)


def uid(test, lane, c):
    return f"{test}-{lane}-{c}"


def cases():
    return {
        "draw" + str(j - 1) if j else "target": v for j, v in enumerate(d.population())
    }


def requests(graph):
    jobs = {}
    rows = graph["tests"]
    choices = cases()
    require(choices.keys() == rows.keys(), "case inventory")
    for label, r in choices.items():
        require(
            [x["lane"] for x in rows[label]] == list(range(8)), "incomplete lane set"
        )
        for path in rows[label]:
            if path["status"] != "stable":
                require(path["status"] == "unresolved", "unknown chain status")
                continue
            for corner in CORNERS:
                tag = uid(label, path["lane"], corner)
                jobs[tag] = (path, directed(path, corner, r["A"]))
    return jobs


def evaluate(mode, graph, views, raw):
    jobs = requests(graph)
    require(jobs.keys() == raw.keys(), "directed response inventory")
    observed = {}
    for k, (path, script) in jobs.items():
        status = inspect(path, raw[k])
        observed[k] = {
            "script": digest(script.encode()),
            "reply": digest(raw[k].encode()),
            "status": status["status"],
            "fs": status.get("required_fs"),
        }
    families = {}
    for kind in PAIRS:
        replicas = organize(mode, kind)
        worst = {}
        for c in CORNERS:
            periods = views[c]["period_fs"]
            v = [[periods[t] for t in group] for group in replicas]
            worst[c] = comparison(v, views[c]["control_fs"], EXPECTED["worst"][kind])
        paths = {}
        for name, choice in cases().items():
            tests = {}
            conditions = [
                [uid(name, i, c) for ids in replicas for i in ids] for c in CORNERS
            ]
            available = [v for row in conditions for v in row if v in observed]
            valid = [v for v in available if observed[v]["status"] == "exact"]
            prior = EXPECTED["target"][kind] if name == "target" else None
            for c, keys in zip(CORNERS, conditions, strict=True):
                if all(k in valid for k in keys):
                    vals = [
                        [observed[uid(name, i, c)]["fs"] for i in pair]
                        for pair in replicas
                    ]
                    tests[c] = comparison(vals, views[c]["control_fs"], prior)
            complete = len(tests) == 3
            # For the non-target controls require the same observed direction in every view.
            uniform = (
                complete
                and tests["tt"]["winner"] is not None
                and len({t["winner"] for t in tests.values()}) == 1
            )
            paths[name] = {
                "command": choice,
                "expected": prior,
                "stable": len(available) // 3,
                "matched": len(valid),
                "complete": complete,
                "views": tests,
                "uniform": uniform,
                "predicted_direction": None
                if prior is None
                else uniform and tests["tt"]["winner"] == prior,
                "clear": uniform and all(t["clear_paired"] for t in tests.values()),
                "all_copies": uniform and all(t["clear_all"] for t in tests.values()),
                "worst_excess_fs": None
                if not complete or prior is None
                else max(t["excess_fs"] for t in tests.values()),
            }
        selected = paths["target"]
        families[kind] = {
            "methods": list(d.METHODS[0:2] if kind == "product" else d.METHODS[2:4]),
            "replicas": replicas,
            "limits": worst,
            "trials": paths,
            "held_prediction_match": worst["tt"]["agrees"],
            "all_extreme_separations": all(t["clear_all"] for t in worst.values()),
            "activation_transferred": selected["stable"] == 4,
            "two_orders": worst["tt"]["agrees"] and selected["predicted_direction"],
            "target_screen": selected["clear"],
        }
    return {
        "mode": mode,
        "plan": d.PLAN,
        "input": d.PIN,
        "queries": observed,
        "families": families,
        "evidence": "conditional_static_timing",
        "physical": False,
        "approved": False,
        "qualified": False,
    }
