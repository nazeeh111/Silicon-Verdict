"""Verify the schedule lower bounds from literal corrupted words and pair partitions.

This reader never imports the optimization program, its loss helper, detector or
firmware. It considers all four-bit masks before normalizing complements.
"""

import itertools as it
import json
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parents[2] / "asic/fourway/records"
METHODS = ["direct", "signed", "binary", "skew"]
NAMES = ["four", "exchange4"]
PREFERENCE = ["binary", "skew", "direct", "signed"]
LINKS = list(it.combinations(range(4), 2))
ORDER = (3, 3, 12, 5, 10, 6, 9, 12)


def need(valid, reason):
    if not valid:
        raise ValueError(reason)


def read(path, stamp):
    body = path.read_bytes()
    need(sha256(body).hexdigest() == stamp, "changed " + path.name)
    return json.loads(body)


def archives():
    outcome = read(
        ARCHIVE / "outcome.json",
        "ecba27246e96ea1f6d4554d6f8b8f7260710d81d07a31aa35df4bdae3d40303d",
    )
    hashes = [
        "0be4b73ac464ed5e675a84e1e900bc3c968d2c114bb3b74d75b974aef567144c",
        "c33f431d4ce94ffdd69a2dfdec43da049897fc6bf180ad6d44f664af47473478",
    ]
    recovered = {}
    for mode, pin in zip(NAMES, hashes, strict=True):
        raw = read(ARCHIVE / mode / (mode + ".json"), pin)
        for c in ("ff", "tt", "ss"):
            rows = raw["answers"]["static"][c]["registers"]["held_max"]
            times = [[] for _ in range(8)]
            for index, v in rows.items():
                if 48 <= int(index) < 112:
                    need(v["fs"] + v["slack_fs"] == 20000000, "clock constraint")
                    times[(int(index) - 48) // 8].append(v["fs"])
            values = tuple(max(row) for row in times)
            desc = outcome["layouts"][mode]["static"][c]
            groups = desc["groups"]
            need(
                all(len(v) == 8 for v in times)
                and sorted(it.chain.from_iterable(groups.values()))
                == list(range(6, 14)),
                "endpoint set",
            )
            assignment = tuple(
                next(j for j, role in enumerate(METHODS) if k in groups[role])
                for k in range(6, 14)
            )
            recovered[mode + "/" + c] = (assignment, values)
    return recovered


@lru_cache(maxsize=1024)
def damaged(word):
    results = set()
    for i in range(-1, len(word)):
        for j in range(-1, len(word)):
            values = list(word)
            if j >= 0:
                values[j] ^= 1
            if i >= 0:
                values[i] = 2
            results.add(bytes(values))
    return frozenset(results)


def words(seq):
    return tuple(tuple(mask >> i & 1 for mask in seq) for i in range(4))


def check_channel():
    # For binary words it suffices to translate one word to zero and
    # permute positions. Check every possible separation up to length 8.
    for n in range(9):
        for k in range(n + 1):
            a = (0,) * n
            b = (1,) * k + (0,) * (n - k)
            need(damaged(a).isdisjoint(damaged(b)) == (k >= 4), "channel threshold")


def assignment(groups):
    return tuple(next(r for r, g in enumerate(groups) if i in g) for i in range(8))


def physical_pairs(available):
    if not available:
        yield ()
        return
    i, *others = available
    for j in others:
        for rest in physical_pairs([k for k in others if k != j]):
            yield ((i, j),) + rest


def powers(vectors):
    # Every unlabeled perfect pairing, followed by each of the 24 names.
    groups = list(physical_pairs(list(range(8))))
    need(len(groups) == 105, "copy partitions")
    possible = {assignment(p) for g in groups for p in it.permutations(g)}
    need(len(possible) == 2520, "attributions")
    known = {v[0] for v in vectors.values()}
    need(len(known) == 2 and known <= possible, "released assignments")
    return {"released": known, "duplicated": possible}


def identify(seq):
    codes = [sum(((m >> j) & 1) << k for k, m in enumerate(seq)) for j in range(4)]
    return tuple((codes[i] ^ codes[j]).bit_count() for i, j in LINKS)


def menu(name, n):
    if name == "issued":
        for subset in it.combinations(range(len(ORDER)), n):
            yield tuple(ORDER[i] for i in subset)
        return
    masks = range(16) if name == "any" else [3, 5, 6, 9, 10, 12]
    for s in it.combinations_with_replacement(masks, n):
        yield tuple(sorted(min(v, 15 - v) for v in s))


@lru_cache(maxsize=48)
def options(name, n):
    allseq = set(menu(name, n))
    graph = {}
    for seq in allseq:
        cut = frozenset(
            pair for pair, d in zip(LINKS, identify(seq), strict=True) if d > 3
        )
        if cut not in graph or seq < graph[cut]:
            graph[cut] = seq
    return len(allseq), graph


@lru_cache(maxsize=20000)
def group_worst(values, attribution):
    return tuple(
        max(v for v, a in zip(values, attribution, strict=True) if a == j)
        for j in range(4)
    )


def costs(periods, r):
    return tuple(
        max(0, v + r - min(periods[k] - r for k in range(4) if k != i))
        for i, v in enumerate(periods)
    )


def verify(document):
    check_channel()
    data = archives()
    need(
        document["physical"] is document["approved"] is False
        and document["decision"] == "HOLD"
        and document["plan"] == "c06745401b0ff76d01418026047c549f7082ff04"
        and document["unit"] == "fs"
        and document["methods"] == METHODS
        and document["distances_in_order"] == list(map(list, LINKS))
        and document["vectors"] == json.loads(json.dumps(data)),
        "scope",
    )
    issued = read(
        HERE / "schedule.json",
        "66a01926f88459a84d17622c2b23993311d141d03e4bf74dd2e785b894918f34",
    )
    need(tuple(issued["reader"]["masks"]) == ORDER, "challenge sequence")
    choices = powers(data)

    @lru_cache(maxsize=256)
    def accepted(family, cut, before):
        legal = []
        for hypothesis in choices[family]:
            if all(
                x == y or (min(x, y), max(x, y)) not in cut
                for x, y in zip(before, hypothesis, strict=True)
            ):
                legal.append(hypothesis)
        return set(legal)

    @lru_cache(maxsize=1024)
    def score(family, cut, key):
        before, values = data[key]
        valid = accepted(family, cut, before)
        need(before in valid, "no valid maps")
        highest = [-(10**20)] * 4
        # Compute the four largest signed gaps independently, with each
        # culprit's lower competitor drawn from that same partition.
        for v in valid:
            t = group_worst(values, v)
            ranks = sorted(range(4), key=t.__getitem__)
            for p in ranks:
                rival = ranks[int(p == ranks[0])]
                highest[p] = max(highest[p], t[p] - t[rival])
        return tuple(max(0, v + 2 * r) for r in (0, 25000) for v in highest)

    def metrics(family, cut):
        result = {}
        for key in data:
            u = score(family, cut, key)
            result[key + "/0"] = min(u[:4])
            result[key + "/25000"] = min(u[4:])
        return result

    rows = 0
    expected = set()
    for fam in choices:
        for category in ("any", "balanced", "issued"):
            name = fam + "/" + category
            expected.add(name)
            curve = document["curves"][name]
            table = curve["budgets"]
            need(len(table) == (9 if category == "issued" else 7), "budget list")
            first = None
            shortest = {k + "/" + str(r): None for k in data for r in (0, 25000)}
            for n, result in enumerate(table):
                rows += 1
                total, graph = options(category, n)
                need(
                    n == result["packets"]
                    and len(graph) == result["graphs"]
                    and total == result["orders"],
                    "candidate count",
                )
                candidates = []
                for cut, seq in graph.items():
                    scores = metrics(fam, cut)
                    candidates.append(
                        (max(scores.values()), sum(scores.values()), seq, scores, cut)
                    )
                loss, agg, seq, _, cut = min(candidates, key=lambda t: t[:3])
                need(
                    loss == result["max_loss_fs"]
                    and agg == result["sum_loss_fs"]
                    and list(seq) == result["masks"]
                    and list(identify(seq)) == result["distances"],
                    "joint optimum",
                )
                if loss == 0 and first is None:
                    first = n
                need(
                    set(result["individual"]) == set(shortest)
                    and set(result["per_table"]) == set(data),
                    "cohort",
                )
                for entry, prior in shortest.items():
                    x, target = min((m[entry], v) for _, _, v, m, _ in candidates)
                    if not x and prior is None:
                        shortest[entry] = n
                    need(
                        result["individual"][entry]
                        == {"loss_fs": x, "masks": list(target)},
                        "individual optimum",
                    )
                for key, (labels, values) in data.items():
                    val = result["per_table"][key]
                    valid = accepted(fam, cut, labels)
                    need(
                        len(valid) == val["maps"]
                        and set(val["radius"]) == {"0", "25000"},
                        "case count",
                    )
                    scores = score(fam, cut, key)
                    for radius, predicted in ((0, scores[:4]), (25000, scores[4:])):
                        chosen = val["radius"][str(radius)]
                        winner = min(
                            PREFERENCE, key=lambda p: predicted[METHODS.index(p)]
                        )
                        idx = METHODS.index(winner)
                        alt = tuple(map(int, chosen["worst_attribution"]))
                        need(
                            alt in valid
                            and chosen["method"] == winner
                            and chosen["loss_fs"] == predicted[idx]
                            and chosen["binary_fs"] == predicted[2]
                            and list(predicted) == chosen["all_costs_fs"]
                            and costs(group_worst(values, alt), radius)[idx]
                            == predicted[idx],
                            "loss or witness",
                        )
                witness = result["witness"]
                if loss == 0:
                    need(witness is None, "spurious certificate")
                    continue
                key = witness["row"]
                need(witness["radius_fs"] == 25000, "wrong radius")
                a = data[key][0]
                q = result["per_table"][key]["radius"]["25000"]
                b = tuple(map(int, q["worst_attribution"]))
                need(q["loss_fs"] == loss, "wrong largest loss")
                enc = words(seq)
                for i, j, line in zip(a, b, witness["compatible_words"], strict=True):
                    observed = bytes(2 if v == "-" else int(v) for v in line)
                    need(
                        observed in damaged(enc[i]) and observed in damaged(enc[j]),
                        "impossible observation",
                    )
            need(
                curve["zero_at"] == first and curve["individual_zero_at"] == shortest,
                "wrong first budget",
            )
            need(
                curve["counts"]
                == [
                    [v, list(shortest.values()).count(v)]
                    for v in sorted(set(shortest.values()), key=str)
                ],
                "histogram",
            )
    need(expected == set(document["curves"]) and rows == 46, "study population")
    return rows


if __name__ == "__main__":
    count = verify(json.loads((HERE / "choices.json").read_bytes()))
    print(
        count,
        "joint optima, 552 per-table decisions and every reported ambiguity witness verified. HOLD",
    )
