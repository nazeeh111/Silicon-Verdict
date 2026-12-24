"""Evaluate digital transaction cost over all classes and allowed loss positions."""

import argparse
import json
from collections import Counter
from hashlib import sha256

from . import controller as c

METHODS = (*c.LIMITS, "greedy", *c.FIXED)


def baseline():
    minimum = json.loads((c.HERE.parent / "minimum.json").read_bytes())
    order = json.loads((c.HERE.parent / "order.json").read_bytes())
    c.need(
        tuple(minimum["objectives"]["diagnose"]["inputs"]) == c.FIXED["short"]
        and tuple(minimum["diagnosis_multicover"][0]["inputs"]) == c.FIXED["protected"]
        and tuple(order["diagnose"][:5]) == c.FIXED["order"],
        "baseline inputs",
    )


def index(lib, k):
    mode = int(k >= c.FIRST)
    image = lib.images[mode]
    return image, image.groups[k - mode * c.FIRST]


def replay(lib, name, k, lost=None, visited=None):
    """Only the simulator reads k. The question generator receives the response."""
    s = lib.session(name)
    while (x := s.query()) is not None:
        if visited is not None:
            visited.add(s.state)
        answer = bytes(col[x] for col in lib.classes[k])
        s.consume(x, None if len(s.spent) == lost else answer)
        c.need(k in s.state and len(s.spent) <= 16, "lost true class or failed to stop")
    c.need(s.lost == (lost is not None), "invalid loss position")
    if s.decided:
        image, group = index(lib, k)
        c.need(
            s.finish(image.mode) == tuple(image.labels[j] for j in group),
            "decoded class",
        )
    return s


def describe(items):
    """A class unresolved on any branch remains pending at every larger budget."""
    count = sum(items.values())
    unresolved = items.get(None, 0)
    return {
        "population": count,
        "stops": {str(k): items[k] for k in sorted(v for v in items if v is not None)},
        "unresolved": unresolved,
        "sum": None if unresolved else sum(k * n for k, n in items.items()),
        "max": None if unresolved else max(items),
        "pending_after_1_to_8": [
            sum(n for k, n in items.items() if k is None or k > t) for t in range(1, 9)
        ],
    }


def evaluate(lib, name):
    states, branches, erased_paths = set(), {}, 0
    timeline = sha256()
    for k in c.initial(name):
        clean = replay(lib, name, k, visited=states)
        c.need(clean.decided, "clean failure")
        length = len(clean.spent)
        all_runs = [clean]
        for j in range(length):
            run = replay(lib, name, k, j)
            c.need(run.spent[: j + 1] == clean.spent[: j + 1], "history leaked")
            if name in c.LIMITS:
                c.need(
                    run.spent[: j + 1] + run.spent[j + 2 :] == clean.spent
                    and run.state == clean.state,
                    "replacement changed continuation",
                )
            all_runs.append(run)
            erased_paths += 1
        for j, run in enumerate(all_runs):
            # Ordinal 0 is clean. Otherwise the lost probe number starts at 1.
            timeline.update(f"{k}:{j}:{run.spent}:{run.state}\n".encode("ascii"))
        cost = (
            max(len(a.spent) for a in all_runs)
            if all(a.decided for a in all_runs)
            else None
        )
        image, group = index(lib, k)
        ambiguous = any(
            sum((i >= c.FIRST) == (k >= c.FIRST) for i in r.state) > 1 for r in all_runs
        )
        branches[k] = (image.mode, len(group), length, cost, clean.spent, ambiguous)
    if name in c.LIMITS:
        c.need(states == set(lib.policies[name]), "spurious node")
        _, _, depth, h = c.LIMITS[name]
        c.need(
            all(rec[2] <= depth and rec[3] == rec[2] + 1 for rec in branches.values()),
            "cap",
        )
        c.need(
            all(branches[i][2] <= h for i in (0, c.FIRST) if i in branches),
            "healthy cap",
        )

    def group(mode):
        sub = [v for v in branches.values() if not mode or mode == v[0]]
        out = {"ambiguous_in_own_image_with_loss": sum(v[5] for v in sub)}
        for j, model in enumerate(("clean", "one_loss"), 2):
            count = Counter()
            for v in sub:
                count[v[j]] += v[1]
            out[model] = {
                "classes": describe(Counter(v[j] for v in sub)),
                "labels": describe(count),
            }
        return out

    return {
        "clean_states": len(states),
        "loss_trials": erased_paths,
        "realized_paths_and_final_states": timeline.hexdigest(),
        "healthy": {
            v[0]: {"inputs": v[4], "loss_max": v[3]}
            for i, v in branches.items()
            if i in (0, c.FIRST)
        },
        "all": group(None),
        "by_image": {
            mode: group(mode)
            for mode in c.MODES
            if any(v[0] == mode for v in branches.values())
        },
    }


def silent(lib):
    """One accepted, unmarked wrong symbol can route to another valid leaf."""
    for true in (0, c.FIRST):
        image, members = index(lib, true)
        s = lib.session("joint")
        history = []
        while (x := s.query()) is not None:
            honest = bytes(c[x] for c in lib.classes[true])
            for word, state in lib.answers(s.state, x).items():
                if word == honest or not c.ready(state):
                    continue
                if not any((i < c.FIRST) == (true < c.FIRST) for i in state):
                    continue
                s.consume(x, word)
                guess = s.finish(image.mode)
                c.need(
                    not set(guess).intersection(image.labels[j] for j in members),
                    "control",
                )
                return {
                    "mode": image.mode,
                    "true": list(image.labels[0]),
                    "prior": history,
                    "input": x,
                    "honest": honest.hex(),
                    "accepted_instead": word.hex(),
                    "wrong_labels": [list(pair) for pair in guess],
                }
            history.append([x, honest.hex()])
            s.consume(x, honest)
    raise ValueError("expected an undetected substitution")


def measurement():
    baseline()
    lib = c.Library()
    doc = {
        "channel": "digital arithmetic only",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "methods": {},
        "one_unflagged_wrong_word": silent(lib),
    }
    for name in METHODS:
        row = evaluate(lib, name)
        doc["methods"][name] = row
        print(name, row["healthy"], flush=True)
        for condition in ("clean", "one_loss"):
            group = row["all"][condition]
            print(
                condition,
                group["classes"],
                "label sum",
                group["labels"]["sum"],
                flush=True,
            )
    return (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode("ascii")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--record", action="store_true", help="first write, fails if present"
    )
    args = ap.parse_args()
    output = c.HERE / "study.json"
    result = measurement()
    if args.record:
        with output.open("xb") as out:
            out.write(result)
    else:
        c.need(output.read_bytes() == result, "changed costs or transcript")
    print("Digital study", sha256(result).hexdigest())


if __name__ == "__main__":
    main()
