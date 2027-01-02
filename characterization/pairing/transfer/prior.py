"""Seal the forecast from settled logic, the old carry, and a new nominal preview."""

import argparse
import json
import re
from fractions import Fraction as F
from itertools import pairwise
from pathlib import Path

from ..decision import cells, margins, number, unique
from ..inputs import DEFAULT, check, digest, inputs
from ..inputs import HERE as PARENT
from ..menu import advise
from ..models import library
from ..projection import ID, project
from ..results import BUDGET, FORECAST, costs, dump, read, write_new
from .preview import GAPS, SCHEDULE, STYLES, TYPES, render

HERE = Path(__file__).resolve().parent
WORDS = cells(4)
PREVIEW = HERE / "preview.json"
FORECAST_FILE = HERE / "forecast.json"
SCOPES = {"pair": STYLES[:2], "menu": STYLES}


def gates():
    files = inputs() | inputs(extra=True)
    tables = {
        name: json.loads(
            files[f"sky130_fd_sc_hd__{name}__tt_025C_1v80.lib.json"], parse_float=F
        )
        for name in TYPES
    }

    def pin(cell, pin):
        return 3 + tables[cell + "_1"]["pin," + pin]["capacitance"] * 1000

    loads = {
        "sum": {
            "g": pin("or2", "A"),
            "p": pin("and3", "A"),
            "j": pin("or2", "B"),
            "y": F(8),
        },
        "product": {
            "g": pin("a21o", "B1"),
            "p": pin("and2", "A"),
            "j": pin("and2", "B"),
            "y": F(8),
        },
        "majority": {"w": pin("maj3", "C"), "y": F(8)},
    }
    areas = {
        s: str(sum(tables[name + "_1"]["area"] for name in gate_set))
        for s, gate_set in (
            ("sum", ("and2", "or2", "and3", "or2")),
            ("product", ("and2", "or2", "a21o", "and2")),
            ("majority", ("and2", "maj3")),
        )
    }
    return loads, areas


def logic(style, a, b, u, v):
    g, p, w = a & b, a | b, u & v
    if style == "sum":
        j = p & u & v
        data = {"g": g, "p": p, "j": j, "y": g | j}
    elif style == "product":
        j = g | (u & v)
        data = {"g": g, "p": p, "j": j, "y": p & j}
    else:
        check(style == "majority", "Unknown circuit")
        data = {"w": w, "y": int(a + b + w >= 2)}
    check(data["y"] == ((a + b + u * v) >> 1), "Arithmetic mismatch")
    return data


def charge(style, cases, loads, settled_each):
    out = {}
    for s in cases:
        u, v, x, y = map(int, s)
        states = [(0, 1)]
        if settled_each and x != y:
            states.append((1 - x, y))
        states.extend([(1, 0), (0, 1)])
        traces = [logic(style, a, b, u, v) for a, b in states]
        score = sum(
            c
            for k, c in loads[style].items()
            for i, j in pairwise(traces)
            if i[k] == 0 and j[k] == 1
        )
        out[s] = score * F(81, 25)
    return out


def preview_records(folder=None, check_inputs=True):
    if folder is None:
        entries = json.loads(PREVIEW.read_text(), object_pairs_hook=unique)
    else:
        names = {f"preview-{a}-{b}" for a, b in SCHEDULE}
        check(
            {p.stem for p in folder.glob("preview-*.json")} == names,
            "Preview membership",
        )
        entries = {
            p.stem: json.loads(p.read_text(), object_pairs_hook=unique)
            for p in folder.glob("preview-*.json")
        }
    check(set(entries) == {f"preview-{a}-{b}" for a, b in SCHEDULE}, "Preview census")
    lib = library(inputs(DEFAULT), TYPES) if check_inputs else None
    for a, b in SCHEDULE:
        record = entries[f"preview-{a}-{b}"]
        check(
            set(record)
            == {"energy_aJ", "steps", "ngspice", "deck_sha256", "data_sha256"},
            "Extra preview fields",
        )
        check(
            all(
                type(record[k]) is str and re.fullmatch("[0-9a-f]{64}", record[k])
                for k in ("deck_sha256", "data_sha256")
            ),
            "Preview identity",
        )
        check(
            type(record["steps"]) is int and record["steps"] >= 8000,
            "Preview sample count",
        )
        if check_inputs:
            deck = render(lib, a, b)[0]
            check(
                record["deck_sha256"] == digest(deck.encode()), "Preview deck changed"
            )
        values = record["energy_aJ"]
        check(
            set(values) == {s + k[:2] for s in STYLES for k in WORDS},
            "Preview controls",
        )
        for pair in values.values():
            check(
                type(pair) is list
                and len(pair) == 2
                and all(type(t) in (int, float) and 0 < t < 1e6 for t in pair),
                "Preview energy",
            )
            check(
                abs(pair[0] - pair[1]) <= max(0.40002, 0.002 * pair[0] + 0.00002),
                "Secondary integral",
            )
    return entries


def tables(entries):
    loads, area = gates()
    recorded = read("carry")
    result = {}
    for gap in GAPS:
        old = costs(recorded, "fine", gap)
        d = {key: old[str(int(key[:2] == "11")) + key[2:]] for key in WORDS}
        # Only the old signed difference transfers. Never use it as an
        # absolute power estimate or to compare with the majority cell.
        transfer = {"sum": d, "product": dict.fromkeys(WORDS, F(0))}
        preview = {}
        for st in STYLES:
            preview[st] = {}
            for word in WORDS:
                a, b = [1000 + int(bit) * gap for bit in word[2:]]
                entry = entries[f"preview-{a}-{b}"]["energy_aJ"][st + word[:2]]
                preview[st][word] = F(str(entry[0])) / 1000
        result[str(gap)] = {
            "settled": {st: charge(st, WORDS, loads, False) for st in STYLES},
            "full_swing": {st: charge(st, WORDS, loads, True) for st in STYLES},
            "old_difference": transfer,
            "schematic": preview,
        }
    return result, area


def balance(p):
    return {word: int(word.count("1") % 2 == p) for word in WORDS}


def permit(given, model, reading=None):
    return advise(given, {"forecast": model}, BUDGET, 1, reading)


def reduce_policy(hist, model):
    allowed = permit(hist, model)
    counter = allowed.get("counter", {})
    return {
        "status": allowed["status"],
        "fixed": allowed["minimax_now"][0],
        "fixed_bound": allowed["best_guarantee"]["now"],
        "eligible": allowed["eligible"],
        "count_events": counter.get("events", []),
        "guaranteed": allowed["best_guarantee"]["one_counter"],
    }


def selected(hist, model, policy, actual):
    """All choices the predeclared policy can return given up to one count error."""
    events = policy["count_events"]
    if not events:
        return [policy["fixed"]]
    truth = sum(actual[s] for s in events)
    choices = set()
    for obs in range(max(0, truth - 1), truth + 2):
        result = permit(hist, model, {"events": events, "count": obs, "error": 1})
        check(result["eligible"], "Forecast counter does not resolve the decision")
        choices.add(result["minimax_now"][0])
    return sorted(choices)


def frame():
    yield "balanced", [balance(0), balance(1)]
    for c in range(2, 8):
        source = project(c, True)
        if source["eligible"]:
            yield "column_" + str(c), [source["histogram"]]


def scenarios(models):
    for g, types in models.items():
        for method, prices in types.items():
            for name, scope in SCOPES.items():
                if all(x in prices for x in scope):
                    yield g, method, name, {x: prices[x] for x in scope}


def forecast(entries):
    all_tables, areas = tables(entries)
    compact = {}
    for g, method, name, model in scenarios(all_tables):
        key = f"{g}/{name}/{method}"
        h = margins(balance(0))
        check(h == margins(balance(1)) and set(h.values()) == {1}, "Triple balance")
        policy = reduce_policy(h, model)
        policy["choices"] = [selected(h, model, policy, balance(p)) for p in (0, 1)]
        compact[key] = policy
    ordered = {
        g: {
            n: {c: {k: str(v) for k, v in rows.items()} for c, rows in u.items()}
            for n, u in types.items()
        }
        for g, types in all_tables.items()
    }
    pins = [
        HERE / n
        for n in (
            "preview.py",
            "devices.json",
            "prior.py",
            "protocol.md",
            "multiplier.v",
            "multiplier.ys",
        )
    ]
    pins += [
        PARENT / n
        for n in (
            "inputs.json",
            "layouts.json",
            "models.py",
            "projection.py",
            "decision.py",
            "menu.py",
            "records/carry.json",
        )
    ]
    return {
        "schema": "sv-mac-prior-1",
        "measurements": 0,
        "physical": False,
        "first_forecast_sha256": FORECAST,
        "frozen_inputs": {
            str(p.relative_to(PARENT)): digest(p.read_bytes()) for p in pins
        },
        "workload_sha256": ID,
        "reg_budget_fJ": str(BUDGET),
        "counter_error": 1,
        "preview_sha256": digest(dump(entries).encode()),
        "cell_area_um2": areas,
        "scope": "carry_output_only",
        "balanced_policies": compact,
        "projected_columns": {str(c): project(c, True) for c in range(2, 8)},
        "energy_fJ_or_signed_difference": ordered,
    }


def locked():
    raw = FORECAST_FILE.read_bytes()
    doc = json.loads(raw, object_pairs_hook=unique)
    check(
        doc["schema"] == "sv-mac-prior-1"
        and doc["measurements"] == 0
        and doc["physical"] is False,
        "Not a simulation forecast",
    )
    check(
        doc["preview_sha256"] == digest(PREVIEW.read_bytes()),
        "Different cheap estimates",
    )
    check(doc["workload_sha256"] == ID, "Different workload")
    check(
        doc["reg_budget_fJ"] == str(BUDGET) and doc["counter_error"] == 1,
        "Changed metric",
    )
    for name, h in doc["frozen_inputs"].items():
        path = PARENT / name
        check(
            path.resolve().is_relative_to(PARENT) and digest(path.read_bytes()) == h,
            "Changed " + name,
        )
    return {
        g: {
            method: {
                c: {k: number(v) for k, v in cost.items()} for c, cost in menu.items()
            }
            for method, menu in options.items()
        }
        for g, options in doc["energy_fJ_or_signed_difference"].items()
    }


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument(
        "--prepare",
        type=Path,
        help="write one tested forecast without replacing a prior one",
    )
    args.add_argument(
        "--replay", type=Path, help="compare a fresh preview after freezing"
    )
    a = args.parse_args()
    entries = preview_records(a.prepare)
    result = forecast(entries)
    if a.prepare:
        write_new(PREVIEW, dump(entries))
        write_new(FORECAST_FILE, dump(result))
    check(dump(result) == FORECAST_FILE.read_text(), "Forecast changed")
    locked()
    if a.replay:
        latest = preview_records(a.replay)
        for k in entries:
            for key, pair in entries[k]["energy_aJ"].items():
                check(
                    max(abs(m - n) for m, n in zip(pair, latest[k]["energy_aJ"][key]))
                    <= 1,
                    "Preview reproduction differed by more than 1 aJ",
                )
        policy = forecast(latest)["balanced_policies"]
        for k, a0 in policy.items():
            check(
                all(
                    a0[name] == result["balanced_policies"][k][name]
                    for name in (
                        "status",
                        "fixed",
                        "eligible",
                        "count_events",
                        "choices",
                    )
                ),
                "Changed policy",
            )
    print("Preview and forecast", digest(FORECAST_FILE.read_bytes()))
    for k, v in sorted(result["balanced_policies"].items()):
        if "settled" not in k:
            print(k, v["status"], v["fixed"], v["choices"])


if __name__ == "__main__":
    main()
