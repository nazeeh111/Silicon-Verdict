"""Recount transfer from archived columns without reading the compiled graph.

Predict actions by replaying the development controller. A missing word stops
the path immediately. Compute prefix bins from development choices together
with the words actually observed in the new image.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from ....check import MODES, need
from .. import controller as c
from . import guards, record


def observe(lib, key, mode, cols):
    predictions = []
    prefix = b""
    active = key not in c.FIXED
    session = lib.session(key) if active else None
    state = "open"
    limit = 5 if active else len(c.FIXED[key])
    for j in range(limit):
        if state == "open":
            x = session.query() if active else c.FIXED[key][j]
            word = guards.at(cols, x)
            prefix += x.to_bytes(2, "little") + word
            if not active:
                if j + 1 == limit:
                    state = "complete"
            elif word not in lib.answers(session.state, x):
                state = "unsupported"
            else:
                session.consume(x, word)
                if session.decided:
                    possible = any(
                        (k >= 486) == (mode == "exchange4") for k in session.state
                    )
                    state = "complete" if possible else "other_image"
        predictions.append((prefix, state))
    need(state != "open", "uncapped path")
    return predictions


def statistics(vectors, weights):
    result = []
    for k, column in enumerate(zip(*vectors, strict=True)):
        size = Counter(history for history, state in column if state != "unsupported")
        item = {
            "tied_class_pairs": sum(n * (n - 1) // 2 for n in size.values()),
            "budget": k + 1,
        }
        for view, counts in (("classes", [1] * len(column)), ("labels", weights)):
            data = Counter()
            for (history, state), n in zip(column, counts, strict=True):
                data[state] += n
                data["total"] += n
                data["probes"] += n * (len(history) // 10)
                if state != "unsupported":
                    if size[history] == 1:
                        data["singleton"] += n
                        if state != "other_image":
                            data["singleton_excluding_other_image"] += n
                    else:
                        data["collision"] += n
            for name in (
                "unsupported",
                "other_image",
                "open",
                "complete",
                "collision",
                "singleton",
                "singleton_excluding_other_image",
            ):
                data.setdefault(name, 0)
            item[view] = dict(data)
        result.append(item)
    return result


def verify(mode, root):
    lib = c.Library()
    data = guards.read(mode, root)
    population = Counter(v[:8] for k, v in data)
    rows = list(population)
    results = json.loads((root / "score.json").read_bytes())
    need(
        results["classes"] == len(rows)
        and results["labels"] == len(data)
        and results["healthy_multiplicity"] == population[rows[0]],
        "population shift",
    )
    need(
        set(results["strategies"]) == {"greedy", "joint", "healthy", *c.FIXED},
        "comparison",
    )
    for key, reference in results["strategies"].items():
        vectors = [observe(lib, key, mode, r) for r in rows]
        fresh = statistics(vectors, list(population.values()))
        need(fresh == reference["at_budget"], "changed transfer scores for " + key)
        last = fresh[-1]["classes"]
        examples = reference["witness"]
        for kind in ("unsupported", "other_image", "collision"):
            need((kind in examples) == bool(last[kind]), "unrecorded failure")
            if kind not in examples:
                continue
            witness = examples[kind]
            j = witness["class"]
            seq = b"".join(
                x.to_bytes(2, "little") + bytes.fromhex(w) for x, w in witness["trace"]
            )
            need(seq == vectors[j][len(witness["trace"]) - 1][0], "example trace")
            need(
                dict(data)[tuple(witness["representative"])][:8] == rows[j],
                "intervention identity",
            )
            if kind == "collision":
                k = witness["second_class"]
                need(
                    dict(data)[tuple(witness["second_representative"])][:8] == rows[k]
                    and rows[j] != rows[k]
                    and vectors[j][-1] == vectors[k][-1]
                    and vectors[j][-1][1] != "unsupported",
                    "false tie",
                )
                x = witness["separating_input"]
                answers = [guards.at(rows[i], x).hex() for i in (j, k)]
                need(
                    answers == witness["answers"] and answers[0] != answers[1],
                    "additional probe",
                )
            else:
                need(vectors[j][-1][1] == kind, "branch classification")
    final = results["strategies"]["joint"]["at_budget"][-1]["classes"]
    need(
        results["primary_collision_or_absent"]
        is bool(final["unsupported"] + final["collision"]),
        "decision",
    )
    print(
        mode,
        "verified all six strategies at 33 budgets,",
        len(rows),
        "classes,",
        len(data),
        "labels",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--store", type=Path)
    args = parser.parse_args()
    verify(args.mode, args.store or record.BASE / args.mode)
