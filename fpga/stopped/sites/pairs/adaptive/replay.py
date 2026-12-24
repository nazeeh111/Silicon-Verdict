"""Exhaustive response-tree replay independent of controller, fit and study.

This reader lets each possible observation split a population simultaneously.
It never calls a diagnosis API on an individual case. Use audit for the
independent verification of the address reduction and optimal sums.
"""

import json
import struct
import zlib
from collections import Counter
from hashlib import sha256
from pathlib import Path

from .lower import columns, need

ROOT = Path(__file__).resolve().parent
ORDER = {
    "short": [17, 31, 61, 77, 122],
    "order": [13, 17, 95, 125, 123],
    "protected": [17, 26, 53, 61, 77, 94, 109, 127],
}
RANGES = {"original": range(486), "exchange": range(486, 912)}


def mapping():
    packet = (ROOT / "address-map.z").read_bytes()
    raw = zlib.decompress(packet)
    need(
        sha256(raw).hexdigest()
        == "7b3b0aee3dc70291ff44d9e31c48803be4ddc5ab7d5a444796bda6fbe2a90a2a",
        "map",
    )
    addresses = {}
    for i, first in enumerate(struct.unpack("<65536H", raw)):
        addresses.setdefault(first, []).append(i)
    return addresses


def word(case, x):
    return bytes(b[x] for b in case)


def members():
    grouped = []
    multiplicities = []
    for mode in ("four", "exchange4"):
        all_rows = columns(mode)
        population = Counter(all_rows[:42] + all_rows[43:])
        grouped.extend(population)
        multiplicities.extend(population.values())
    need(len(grouped) == 912 and sum(multiplicities) == 1724, "observational classes")
    return grouped, multiplicities


def witness(blob):
    actions = {}
    active = None
    for line in blob.decode("ascii").splitlines():
        if line.startswith("POLICY "):
            _, name, cost, first = line.split()
            need(active is None and name not in actions, "extra policy")
            actions[name] = active = {}
        elif line == "END":
            root = tuple(RANGES.get(name, range(912)))
            need(active[root] == int(first), "first probe")
            need(sum(len(key) for key in active) == int(cost), "tree sum")
            active = None
        else:
            x, *cases = map(int, line.split())
            key = tuple(cases)
            need(active is not None and key not in active and 0 <= x < 65536, "query")
            active[key] = x
    need(
        active is None and set(actions) == {"original", "exchange", "joint", "healthy"},
        "tree inventory",
    )
    return actions


def separated(group):
    return max(Counter(i // 486 for i in group).values()) < 2


def sets(group, fields):
    parts = {}
    for i in group:
        parts.setdefault(fields[i], []).append(i)
    return tuple(tuple(part) for part in parts.values())


def ties(keys, group):
    # Number of same-word, same-image pairs before the next probe.
    count = {}
    pairs = 0
    for i in group:
        key = (i // 486, keys[i])
        old = count.get(key, 0)
        pairs += old
        count[key] = old + 1
    return pairs


def histogram(values):
    resolved = [x for x in values if x is not None]
    known = len(values) == len(resolved)
    return {
        "population": len(values),
        "unresolved": len(values) - len(resolved),
        "sum": sum(resolved) if known else None,
        "max": max(resolved) if known else None,
        "stops": dict(Counter(map(str, resolved))),
        "pending_after_1_to_8": [
            len(values) - sum(x <= j for x in resolved) for j in range(1, 9)
        ],
    }


class Reader:
    def __init__(self):
        self.rows, self.weights = members()
        self.orders = witness((ROOT / "choices.txt").read_bytes())
        self.preimages = mapping()
        self.values = {x: [word(row, x) for row in self.rows] for x in self.preimages}
        self.greedy_cache = {}
        self.results = json.loads((ROOT / "study.json").read_bytes())

    def branch(self, group, x):
        if x in self.values:
            return sets(group, self.values[x])
        return sets(group, {i: word(self.rows[i], x) for i in group})

    def greedy(self, group, path):
        if group not in self.greedy_cache:
            self.greedy_cache[group] = [
                (ties(v, group), r) for r, v in self.values.items()
            ]
        # Reconsider *all* addresses after a loss, even when the preferred
        # input is no longer available in its equivalence class.
        return min(
            (score, x)
            for score, r in self.greedy_cache[group]
            for x in self.preimages[r][: len(path) + 1]
            if x not in path
        )[1]

    def spare(self, group, path, original):
        result = []
        for r, xs in self.preimages.items():
            if sets(group, self.values[r]) == original:
                result.extend(k for k in xs[: len(path) + 1] if k not in path)
        need(result, "failed to find second input")
        return min(result)

    def run(self, name, submitted=None):
        seen, runs = set(), {}
        tree = self.orders.get(name) if submitted is None else submitted
        population = tuple(RANGES.get(name, range(912)))

        def explore(group, path, erased, retry):
            ready = separated(group)
            spent = len(path)
            if ready or (name in ORDER and spent == len(ORDER[name])):
                for i in group:
                    need((i, erased) not in runs, "branch overlap")
                    runs[i, erased] = (path, group, ready)
                return
            need(spent < 16, "exhausted horizon")
            if not erased:
                seen.add(group)
            if retry is not None:
                x = retry
            elif tree is not None:
                need(group in tree, "missing decision")
                x = tree[group]
            elif name == "greedy":
                x = self.greedy(group, path)
            else:
                x = ORDER[name][spent]
            need(x not in path, "reused address")
            split = self.branch(group, x)
            if tree is not None:
                need(len(split) > 1, "useless decision")
            next_path = path + [x]
            for b in split:
                explore(b, next_path, erased, None)
            if not erased:
                extra = None if tree is None else self.spare(group, next_path, split)
                if extra is not None:
                    need(self.branch(group, extra) == split, "replacement failed")
                explore(group, next_path, spent + 1, extra)

        explore(population, [], 0, None)
        if tree is not None:
            need(seen == set(tree), "unreachable choice")
        costs, good, timeline = {}, {}, sha256()
        for i in population:
            path, group, complete = runs[i, 0]
            need(complete, "unresolved clean class")
            maximum = 0
            ambiguous = False
            for loss in range(len(path) + 1):
                seq, leaf, decided = runs.pop((i, loss))
                timeline.update(f"{i}:{loss}:{seq}:{leaf}\n".encode("ascii"))
                if not decided:
                    maximum = None
                    ambiguous |= sum(i // 486 == j // 486 for j in leaf) > 1
                elif maximum is not None:
                    maximum = max(maximum, len(seq))
                if tree is not None:
                    need(
                        leaf == group and len(seq) == len(path) + (loss != 0),
                        "loss changed class",
                    )
            costs[i] = len(path), maximum, ambiguous
            if i in (0, 486):
                good["four" if not i else "exchange4"] = {
                    "inputs": path,
                    "loss_max": maximum,
                }
        need(not runs, "extra paths")
        summary = self.results["methods"][name]
        need(summary["healthy"] == good, "healthy decision")
        need(summary["clean_states"] == len(seen), "clean decision count")
        need(
            summary["realized_paths_and_final_states"] == timeline.hexdigest(),
            "transcript",
        )
        need(
            summary["loss_trials"] == sum(v[0] for v in costs.values()), "loss coverage"
        )
        for lo, hi, mode in ((0, 912, None), (0, 486, "four"), (486, 912, "exchange4")):
            cohort = [i for i in population if lo <= i < hi]
            if not cohort:
                continue
            target = summary["by_image"][mode] if mode else summary["all"]
            need(
                target["ambiguous_in_own_image_with_loss"]
                == sum(costs[i][2] for i in cohort),
                "own-mode tie",
            )
            for j, tag in enumerate(("clean", "one_loss")):
                need(
                    target[tag]["classes"] == histogram([costs[i][j] for i in cohort]),
                    "class profile",
                )
                need(
                    target[tag]["labels"]
                    == histogram(
                        [costs[i][j] for i in cohort for _ in range(self.weights[i])]
                    ),
                    "label profile",
                )
        print(
            name,
            len(population),
            "clean paths and",
            summary["loss_trials"],
            "losses verified",
        )

    def adverse(self):
        report = self.results["one_unflagged_wrong_word"]
        need(
            report["mode"] == "four"
            and report["true"] == [0, 0]
            and not report["prior"],
            "adverse case",
        )
        x = self.orders["joint"][tuple(range(912))]
        received = bytes.fromhex(report["accepted_instead"])
        need(
            report["input"] == x and word(self.rows[0], x).hex() == report["honest"],
            "healthy probe",
        )
        survivors = [i for i, row in enumerate(self.rows) if word(row, x) == received]
        need(0 not in survivors and separated(survivors), "need a silent error")
        raw = columns("four")
        obs = [j for j, v in enumerate(raw) if j != 42 and word(v, x) == received]
        index = json.loads((ROOT.parent / "recordings/four/index.json").read_bytes())
        need(
            report["wrong_labels"] == [index["rows"][j][:2] for j in obs] and obs,
            "silent class",
        )

    def verify(self):
        need(
            self.results["physical"] is self.results["approved"] is False
            and self.results["decision"] == "HOLD",
            "scope",
        )
        for name in (*self.orders, "greedy", *ORDER):
            self.run(name)
        self.adverse()


if __name__ == "__main__":
    Reader().verify()
