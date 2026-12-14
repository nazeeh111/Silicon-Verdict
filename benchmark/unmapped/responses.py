"""Independently account for each model choice, including duplicate labels."""

import argparse
import json
from collections import Counter
from decimal import Decimal

import digits
import issue
import judgment
import rewrite as r
from rewrite import encoded, hashfile, require

RUNTIME = r.RESULT / "runtime.json"
PIN = "2a46b645953192ec1cb2bfe09379e0f47cffebb25b1972581166c351e31d97f2"
SUMMARY = r.RESULT / "generation.json"


def provenance():
    runtime = json.loads(RUNTIME.read_bytes())
    require(
        hashfile(RUNTIME) == PIN
        and runtime["driver_sha256"] == hashfile(digits.DRIVER)
        and runtime["weights_sha256"] == digits.WEIGHT
        and runtime["build_sha256"] == hashfile(r.HOME / "native.sh"),
        "runtime record",
    )
    old = json.loads((r.HOME.parent / "recoding/choices.json").read_bytes())
    first = old["tasks"]["k05x17"]["replies"][0]
    smoke = runtime["smoke"]
    a, b = smoke["responses"]
    require(
        a == b != first["response"]
        and r.sha(first["prompt"].encode()) == smoke["prompt_sha256"]
        and a.split()[0] == first["response"].split()[0] == "102"
        and all(
            digits.score(x).index(max(digits.score(x))) == 3
            for x in (a, first["response"])
        ),
        "backend control",
    )
    return runtime


def choices(call):
    # Match each sign to the four response columns explicitly. Check exact
    # decimal sums in addition to the issuer's floating point computation.
    u, v = call["before"]
    signs = [(x * (u % 2), y * (v % 2)) for x in [1, -1] for y in [1, -1]]
    scores = [Decimal(0)] * 4
    winners = []
    tokens = []
    for turn, row in enumerate(call["trace"]):
        tok, *body = row["response"].split()
        tokens.append(int(tok))
        require(body[::2] == ["32", "33", "34", "35"], "token IDs")
        logits = list(map(Decimal, body[1::2]))
        require(all(x.is_finite() for x in logits), "invalid logits")
        for col, value in enumerate(logits):
            index = (turn + col) % 4
            scores[index] += value
            i, j = signs[index]
            label = f"{'ABCD'[col]}: ({i},{j}) then ({(u - i) // 2},{(v - j) // 2})"
            require(row["prompt"].splitlines()[3 + col] == label, "incorrect offer")
        winners.append(signs[(turn + logits.index(max(logits))) % 4])
    chosen = scores.index(max(scores))
    require(
        len(winners) == 4
        and len(set(tokens)) == 1
        and chosen == call["choice"]
        and list(signs[chosen]) == call["selected"]
        and (len(set(winners)) == 1) == call["unanimous"],
        "digit vote",
    )
    # Sensitivity concerns the decoded arithmetic pair, not the letters on
    # two interchangeable options. Do not conflate this margin with confidence.
    alt = max(v for i, v in enumerate(scores) if signs[i] != signs[chosen])
    return {
        "tokens": sum(tokens),
        "margin": str(scores[chosen] - alt),
        "distinct_offers": len(set(signs)),
        "votes": winners.count(signs[chosen]),
        "first_agrees": winners[0] == signs[chosen],
    }


def summarize():
    provenance()
    frame, book = issue.verify()
    trace = json.loads(digits.TRACE.read_bytes())
    index = {(c["task"], c["bit"]): c for c in trace["calls"]}
    require(len(index) == len(trace["calls"]), "duplicate call")
    output = {}
    for cohort, keys in judgment.population(frame).items():
        usage = Counter()
        votes = Counter()
        total = Counter()
        observed = {}
        for k in keys:
            values = trace["steps"][k]
            orig = list(r.FRAME[k])
            x, y = orig
            decision = {}
            for i, (a, b) in enumerate(values):
                require(
                    a in (-1, 0, 1)
                    and b in (-1, 0, 1)
                    and (x - a) % 2 == (y - b) % 2 == 0,
                    "illegal signed digit",
                )
                if i < 7 and (x % 2 or y % 2):
                    c = index.pop((k, i))
                    require(
                        c["before"] == [x, y] and c["selected"] == [a, b], "prior state"
                    )
                    vote = decision[str(i)] = choices(c)
                    usage[str(i)] += 1
                    votes[str(vote["votes"])] += 1
                    total["decisions"] += 1
                    total["prompts"] += 4
                    total["tokens"] += vote["tokens"]
                    total["two_distinct"] += int(vote["distinct_offers"] == 2)
                    total["differs_from_first"] += int(not vote["first_agrees"])
                    total["zero_margins"] += int(Decimal(vote["margin"]) == 0)
                else:
                    require([a, b] == [x % 2, y % 2], "forced digit")
                x, y = (x - a) // 2, (y - b) // 2
            require(
                len(values) == 8
                and orig
                == [
                    sum(v[j] << i for i, v in enumerate(values)) % 256 for j in range(2)
                ],
                "coefficient reconstruction",
            )
            group = book["programs"][k]
            same = [
                m
                for m in r.METHODS
                if m != "digits" and group[m]["source"] == group["digits"]["source"]
            ]
            total["distinct_sources"] += int(not same)
            observed[k] = {"matches": same, "decisions": decision}
        output[cohort] = {
            "totals": dict(total),
            "tasks": observed,
            "by_bit": [usage[str(i)] for i in range(8)],
            "votes_per_selection": [votes[str(i)] for i in range(5)],
        }
    require(not index, "extra responses")
    return {
        "runtime": PIN,
        "issued": hashfile(issue.LOCK),
        "trace": hashfile(digits.TRACE),
        "cohorts": output,
        "physical": False,
        "schema": "sv-before-generation-1",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    result = summarize()
    if args.record:
        with SUMMARY.open("xb") as out:
            out.write(encoded(result))
    require(SUMMARY.read_bytes() == encoded(result), "changed generation audit")
    for k, v in result["cohorts"].items():
        print(k, v["totals"], v["by_bit"], v["votes_per_selection"])
