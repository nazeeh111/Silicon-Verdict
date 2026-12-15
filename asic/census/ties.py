"""After the frozen census, diagnose order dependence of tied control-limited scores."""

import argparse
import gzip
import json
from collections import Counter, defaultdict

from .pressure import BASE, GAP, LABELS, RECORDS, ensure, observation, sha

RULES = ("first", "last", "lead", "abstain")


def choice(rule, leads, headroom):
    ensure(rule in RULES and len(leads) == 2, "tie policy")
    a, b = leads
    u, v = min(a, headroom), min(b, headroom)
    if u != v:
        return int(v > u)
    return {"first": 0, "last": 1, "lead": int(b > a), "abstain": None}[rule]


def one(pred, headroom, differences):
    a, b = pred["leads"]
    h = pred["headroom"]
    locked = choice("first", (a, b), h)
    ensure(
        locked == pred["winner"] and pred["score"] == min(max(a, b), h), "changed guess"
    )
    tied = choice("abstain", (a, b), h) is None
    clipped = h <= min(a, b)
    ensure(tied == (clipped or a == b), "invalid tie")
    order = 0 if min(differences) > 0 else 1 if max(differences) < 0 else None
    info = Counter(requests=1)
    if order is None:
        info["mixed"] += 1
    else:
        info["strict"] += 1
        info["winner_" + str(order)] += 1
    info["ties"] += int(tied)
    info["saturation"] += int(clipped and a != b)
    info["lead_ties"] += int(a == b)
    info["shared_cap_binds"] += int(h < max(a, b))
    info["strict_actual_and_predicted"] += int(not tied and order is not None)
    info["strict_reversals"] += int(not tied and order is not None and locked != order)
    info["capped_reversals"] += int(tied and order is not None and locked != order)
    info["possible"] += int(
        min(headroom, max(min(differences), -max(differences))) > GAP
    )
    for rule in RULES:
        k = choice(rule, (a, b), h)
        if k is None:
            continue
        info[rule + "_orders"] += 1
        info[rule + "_uniform"] += int(order is not None)
        info[rule + "_reversals"] += int(order is not None and k != order)
        advantages = [(1 - 2 * k) * d for d in differences]
        info[rule + "_loss_fs"] += sum(max(0, -v) for v in advantages)
        info[rule + "_passes"] += int(min(headroom, min(advantages)) > GAP)
    return info


def compute():
    forecast = gzip.decompress((BASE / "forecasts.json.gz").read_bytes())
    paths = gzip.decompress((BASE / "paths.json.gz").read_bytes())
    reply = (RECORDS / "response.json").read_bytes()
    f = json.loads(forecast)
    inputs = json.loads(paths)
    outcomes = json.loads(reply)
    book = json.loads((RECORDS / "scores.json").read_bytes())
    ensure(
        sha(forecast) == outcomes["registration"] == book["registration"]
        and sha(paths) == outcomes["paths"]
        and not book["withheld"]
        and not outcomes["approved"]
        and not outcomes["physical"],
        "wrong response",
    )
    ref = {"scripts": f["scripts"], "controls": inputs["controls"]}
    strata = defaultdict(Counter)
    seen = {}
    for label, request in sorted(f["rows"].items()):
        if request["set"] != "new":
            continue
        identity, h, deltas = observation(inputs["tasks"][label], outcomes, ref)
        v = {m: one(request["estimates"][m], h, deltas) for m in LABELS}
        key = (request["arm"], identity)
        if key not in seen:
            seen[key] = v
            for m in LABELS:
                strata["one_per_script_set", m].update(v[m])
        else:
            ensure(
                seen[key] == v, "different outcomes or actions for duplicate command"
            )
        for m in LABELS:
            strata["all_requests", m].update(v[m])
            strata[request["arm"], m].update(v[m])
    data = {}
    for (group, method), values in sorted(strata.items()):
        ensure(
            values["ties"] == values["saturation"] + values["lead_ties"]
            and values["strict_reversals"] + values["capped_reversals"]
            == values["first_reversals"],
            "tie classes",
        )
        if group in book["groups"]["new"]:
            old = book["groups"]["new"][group]["policies"][method]["population"]
            ensure(
                old["n"] == values["requests"]
                and old["strict"] == values["strict"]
                and old["orders"].get("reversal", 0) == values["first_reversals"]
                and old["actual_passes"] == values["first_passes"],
                "changed frozen result",
            )
        data.setdefault(group, {})[method] = dict(values)
    return {
        "schema": "sv-capped-score-1",
        "evidence": "conditional_static_timing",
        "physical": False,
        "approved": False,
        "post_study": True,
        "forecasts": sha(forecast),
        "responses": sha(reply),
        "rates": data,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    x = compute()
    path = RECORDS / "ties.json"
    buf = (json.dumps(x, sort_keys=True, indent=2) + "\n").encode()
    if args.record:
        with path.open("xb") as out:
            out.write(buf)
    ensure(buf == path.read_bytes(), "different counters")
    for key, v in x["rates"]["all_requests"].items():
        print(
            key,
            v["strict"],
            v["ties"],
            v["lead_ties"],
            v["strict_actual_and_predicted"],
            v["strict_reversals"],
            [v[r + "_reversals"] for r in RULES],
        )
