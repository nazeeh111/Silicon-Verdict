"""Replay read-only probe graphs on a separately decoded implementation."""

import argparse
import json
from collections import Counter
from pathlib import Path

from ....check import MODES, formatted, need
from .. import controller
from . import columns, model, synthesis


def graphs():
    synthesis.pinned()
    frozen = json.loads((synthesis.HERE.parent / "probes.json").read_bytes())
    need(
        frozen["primary"] == "joint"
        and frozen["basis"] == controller.CHOICES
        and frozen["digital_only"] is True,
        "registered graph",
    )
    return frozen["graphs"], frozen["fixed"]


def path(mode, case, graph, order):
    """The answers affect graph traversal. The mode affects only terminal annotation."""
    need((graph is None) != (order is None), "strategy")
    node = 0
    trace = []
    flags = []
    history = []
    status = "open"
    for j in range(len(order) if order is not None else 5):
        if status == "open":
            x = order[j] if graph is None else graph[node]["x"]
            need(
                type(x) is int and 0 <= x < 65536 and x not in [k for k, _ in history],
                "repeated question",
            )
            word = bytes(col[x] for col in case).hex()
            history.append((x, word))
            if graph is None:
                if j + 1 == len(order):
                    status = "complete"
            else:
                after = graph[node]["next"].get(word)
                if after is None:
                    status = "unsupported"
                elif type(after) is int:
                    need(node < after < len(graph), "non-forward edge")
                    node = after
                else:
                    same = any((i >= 486) == (mode == "exchange4") for i in after)
                    status = "complete" if same else "other_image"
        trace.append(tuple(history))
        flags.append(status)
    need(status != "open", "unresolved controller at cap")
    return trace, flags


def sample(groups, index, history):
    return {
        "class": index,
        "representative": groups[index][0],
        "trace": [[x, s] for x, s in history],
    }


def summary(mode, cases, groups, graph, order):
    paths = [path(mode, case, graph, order) for case in cases]
    witness = {}
    reports = []
    for i in range(len(paths[0][0])):
        bins = {}
        costs = {"classes": Counter(), "labels": Counter()}
        for j, (history, state) in enumerate(paths):
            key = history[i]
            bins.setdefault(key, []).append(j)
            for label, n in (("classes", 1), ("labels", len(groups[j]))):
                costs[label][state[i]] += n
                costs[label]["probes"] += n * len(key)
                costs[label]["total"] += n
        tally = Counter()
        for key, ids in bins.items():
            j = ids[0]
            state = paths[j][1][i]
            need(
                all(paths[k][1][i] == state for k in ids),
                "history-dependent classification",
            )
            if state == "unsupported":
                witness.setdefault("unsupported", sample(groups, j, key))
                continue
            if state == "other_image":
                witness.setdefault(state, sample(groups, j, key))
            bucket = "singleton" if len(ids) == 1 else "collision"
            if len(ids) > 1:
                tally["tied_class_pairs"] += len(ids) * (len(ids) - 1) // 2
            for k in ids:
                costs["classes"][bucket] += 1
                costs["labels"][bucket] += len(groups[k])
                if bucket == "singleton" and state != "other_image":
                    costs["classes"]["singleton_excluding_other_image"] += 1
                    costs["labels"]["singleton_excluding_other_image"] += len(groups[k])
        for group in costs.values():
            for k in (
                "open",
                "complete",
                "unsupported",
                "other_image",
                "singleton",
                "collision",
                "singleton_excluding_other_image",
            ):
                group.setdefault(k, 0)
            need(
                group["total"]
                == group["unsupported"] + group["singleton"] + group["collision"]
                == sum(
                    group[k] for k in ("open", "complete", "other_image", "unsupported")
                ),
                "coverage",
            )
        reports.append(
            {"budget": i + 1, **costs, "tied_class_pairs": tally["tied_class_pairs"]}
        )
    for key, ids in bins.items():
        if len(ids) > 1 and paths[ids[0]][1][-1] != "unsupported":
            j, k = ids[:2]
            # Give a concrete input outside this observed path that separates
            # the two classes. It never feeds back into a frozen decision.
            x = next(
                x
                for x in range(65536)
                if any(
                    left[x] != right[x]
                    for left, right in zip(cases[j], cases[k], strict=True)
                )
            )
            witness["collision"] = {
                **sample(groups, j, key),
                "second_class": k,
                "second_representative": groups[k][0],
                "separating_input": x,
                "answers": [bytes(col[x] for col in cases[p]).hex() for p in (j, k)],
            }
            break
    final = reports[-1]["classes"]
    need(
        final["open"] == 0 and not (final["collision"] and "collision" not in witness),
        "terminal support",
    )
    return {"at_budget": reports, "witness": witness}


def evaluate(mode, cases, groups):
    gs, fx = graphs()
    rows = {}
    for name, g in gs.items():
        rows[name] = summary(mode, cases, groups, g, None)
    for name, order in fx.items():
        rows[name] = summary(mode, cases, groups, None, order)
    n = rows["joint"]["at_budget"][4]["classes"]
    return {
        "image": mode,
        "labels": sum(map(len, groups)),
        "classes": len(groups),
        "healthy_multiplicity": len(groups[0]),
        "strategies": rows,
        "primary_collision_or_absent": n["collision"] + n["unsupported"] > 0,
        "decision": "HOLD",
        "physical": False,
        "approved": False,
    }


def development():
    document = json.loads((synthesis.HERE.parent / "study.json").read_bytes())[
        "methods"
    ]
    for image in controller.catalog():
        cases = [image.samples[g[0]][:8] for g in image.groups]
        groups = [[list(image.labels[i]) for i in g] for g in image.groups]
        report = evaluate(image.mode, cases, groups)
        need(not report["primary_collision_or_absent"], "training failure")
        for name, data in report["strategies"].items():
            final = data["at_budget"][-1]
            need(
                final["classes"]["singleton"] == len(cases)
                and not final["classes"]["other_image"],
                "retained classes",
            )
            if name in ("joint", "healthy", "greedy"):
                for label in ("classes", "labels"):
                    want = document[name]["by_image"][image.mode]["clean"][label]["sum"]
                    need(final[label]["probes"] == want, "training cost")
            else:
                need(
                    final["classes"]["probes"] == len(cases) * len(data["at_budget"]),
                    "fixed budget",
                )
        print(
            image.mode,
            len(cases),
            "development classes, exact policy replay",
            flush=True,
        )


def compute(mode, pins, store, *, origin="macos"):
    trial = model.Trial(mode, pins, origin=origin)
    need(
        formatted(columns.verify(trial, store))
        == (store / "readback.json").read_bytes(),
        "unchecked responses",
    )
    info, cols = columns.unpack(store, trial)
    classes = {}
    for a, b, *fields in info["rows"]:
        classes.setdefault(tuple(fields[:8]), []).append([a, b])
    cases = [tuple(cols[i] for i in row) for row in classes]
    groups = list(classes.values())
    doc = evaluate(mode, cases, groups)
    return doc


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("pins", type=Path)
    ap.add_argument("store", type=Path)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    development()
    result = compute(args.mode, args.pins, args.store)
    for label, row in result["strategies"].items():
        for edge in [4, 7] if label == "protected" else [4]:
            print(args.mode, label, edge + 1, row["at_budget"][edge]["classes"])
    if args.record:
        synthesis.put(args.store, "score.json", formatted(result))
    need((args.store / "score.json").read_bytes() == formatted(result), "scores")
