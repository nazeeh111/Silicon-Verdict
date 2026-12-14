"""Freeze every conditional estimate and all ranked lists before new queries."""

import gzip
import json
from argparse import ArgumentParser
from collections import Counter

from asic.deployment import conditional, panel, shared
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require

from . import fit, inputs, pilot

FILE = inputs.HERE / "forecasts.json.gz"
CHOICES = inputs.HERE / "selection.json"
PIN = "2967c041cf0c952701c6c4ef64a106319261c6382a995b0a7d8cc7f9a86b3139"
GROUPS = ("new", "shared", "pilot")
POLICIES = (*fit.POLICIES, "draw")
BUDGETS = (1, 8)


def training_words(book):
    return {
        choice["word"]
        for entries in book["arms"].values()
        for choice in [*entries["draw"], entries["target"]]
    }


def select(entries, method):
    def key(k):
        r = entries[k]
        if method == "draw":
            return shared.priority(r["arm"], r["bit"], r["word"])
        pred = r["estimates"][method]
        return (-pred["score"], pred["winner"], r["bit"], r["word"])

    return sorted(entries, key=key)[: max(BUDGETS)]


def common(task):
    return {key: task[key] for key in ("word", "bit", "arm", "group")}


def label(word, overlap, commands):
    return "pilot" if word in commands else "shared" if overlap else "new"


def generate():
    data = inputs.read()
    book, samples = pilot.read()
    training = training_words(book)
    require(len(training) == 27, "pilot commands")
    rules = fit.learn(samples)
    identities = inputs.calls(data)
    predictions = {}
    calls = set()
    for side in panel.SIDES:
        for c in CORNERS:
            for k, t in data["paths"][side].items():
                link = identities[side][c][k]
                calls.add((side, link))
                record = fit.estimates(t["timing"][c], rules[c])
                if (side, link) in samples:
                    require(
                        samples[side, link][:2] == (c, t), "ambiguous training path"
                    )
                predictions[side, c, k] = record
    require(samples.keys() <= calls, "missing queries")
    original = json.loads(gzip.decompress(shared.FRAME.read_bytes()))
    comparison = {
        inputs.name(a, r["bit"], r["word"]): r
        for a, rows in original.items()
        for r in rows
    }
    plans = {}
    for tag, row in sorted(data["tasks"].items()):
        overlaps = 0
        corners = []
        lane_predictions = []
        for s in panel.SIDES:
            for c in CORNERS:
                keys = row["paths"][s]
                overlaps += sum((s, identities[s][c][k]) in samples for k in keys)
                corners.append(book["controls_fs"][s][c])
                lane_predictions.append([predictions[s, c, k] for k in keys])
        estimates = {
            k: fit.margins([[t[k] for t in line] for line in lane_predictions], corners)
            for k in fit.POLICIES
        }
        ref = comparison.pop(tag)
        old = estimates["interval"]
        require(
            (ref["class"], ref["margin"], ref["control"])
            == (row["group"], old["leads"], old["headroom"])
            and old["score"] == min(max(ref["margin"]), ref["control"]),
            "score drift",
        )
        plans[tag] = {
            **common(row),
            "pilot_matches": overlaps,
            "set": label(row["word"], overlaps, training),
            "estimates": estimates,
        }
    require(not comparison, "incomplete frame")
    selections = {}
    for group in GROUPS:
        selections[group] = {}
        for arm in panel.ARMS:
            chosen = {
                k: r for k, r in plans.items() if r["set"] == group and r["arm"] == arm
            }
            selections[group][arm] = {
                "n": len(chosen),
                "words": len({r["word"] for r in chosen.values()}),
                "classes": len({r["group"] for r in chosen.values()}),
                "overlap_histogram": {
                    str(k): v
                    for k, v in Counter(
                        r["pilot_matches"] for r in chosen.values()
                    ).items()
                },
                "shortlists": {p: select(chosen, p) for p in POLICIES},
            }
    summary = {
        "schema": "sv-timing-census-forecast-1",
        "paths": inputs.PIN,
        "plan": inputs.PLAN,
        "pilot": conditional.PIN,
        "training_queries": len(samples),
        "scripts": len(calls),
        "budgets": list(BUDGETS),
        "weights": {c: [str(q) for q in v] for c, v in rules.items()},
        "groups": selections,
        "approved": False,
        "physical": False,
        "evidence": "prediction",
        "assignments": digest(inputs.encoded(plans)),
        "indices": digest(inputs.encoded(identities)),
    }
    return inputs.encoded({"summary": summary, "rows": plans, "scripts": identities})


def read():
    body = gzip.decompress(FILE.read_bytes())
    require(
        digest(body) == PIN and digest(inputs.SPEC.read_bytes()) == inputs.PLAN,
        "changed lock",
    )
    data = json.loads(body)
    s = data["summary"]
    require(
        formatted(s) == CHOICES.read_bytes()
        and s["paths"] == inputs.PIN
        and s["plan"] == inputs.PLAN
        and s["pilot"] == conditional.PIN
        and s["physical"] is s["approved"] is False
        and s["evidence"] == "prediction"
        and s["assignments"] == digest(inputs.encoded(data["rows"]))
        and s["indices"] == digest(inputs.encoded(data["scripts"]))
        and len(data["rows"]) == 4265
        and s["training_queries"] == 600,
        "selection",
    )
    return data


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    cli.add_argument(
        "--check", action="store_true", help="Check digests without regenerating"
    )
    args = cli.parse_args()
    if args.issue:
        require(PIN is None and not args.check, "already frozen")
        raw = generate()
        s = json.loads(raw)["summary"]
        with FILE.open("xb") as f:
            f.write(gzip.compress(raw, mtime=0))
        with CHOICES.open("xb") as f:
            f.write(formatted(s))
        print("ISSUE", digest(raw))
    else:
        s = read()["summary"]
        if not args.check:
            require(generate() == gzip.decompress(FILE.read_bytes()), "forecast replay")
    print(
        s["scripts"],
        "queries",
        {k: [v[a]["n"] for a in panel.ARMS] for k, v in s["groups"].items()},
    )
