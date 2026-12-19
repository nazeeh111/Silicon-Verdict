"""Replay the frozen rule across the test frame and the complete input census."""

import argparse
import csv
import gzip
import io
from collections import Counter
from itertools import combinations
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import fitting, forms, gates, ranking, sources
from . import workload as w

TRAINING_REVISION = "f5bd5b4a46f248a0abb6d4d14c1ea1650d653f54"
PLAN = "0af86a13708027e919effa87b535522858944bf0"
PHASES = ("train", "test", "all", "single", "test_single")
BASE = ("incident", "diagonal", "ground", "lower", "upper")
RULES = ("printed", "fit_constant", *BASE, "midpoint", "fit", "full")
NUM = len(forms.NAMES)
REV = "diagonal_reversals"
SCALE = w.PER_FF
K = ranking.FULL


def proof(rows):
    """Upper against lower, with no credit at equality or unresolved rounding."""
    passed = [
        k
        for k, r in enumerate(rows)
        if all(
            k == j or r[NUM + ranking.HIGH] < other[ranking.LOW]
            for j, other in enumerate(rows)
        )
    ]
    require(len(passed) <= 1, "contradictory certificates")
    return passed[0] if passed else None


def gap(rows, key, truth):
    if key in truth:
        return 0, 0
    a, b = rows[key], rows[truth[0]]
    lo, hi = max(0, a[K] - b[NUM + K]), a[NUM + K] - b[K]
    require(0 <= lo <= hi, "negative regret")
    return lo, hi


def initials(mode):
    return {
        "n": 0,
        "changing": 0,
        "full_ties": 0,
        "certified": 0,
        "false_certificates": 0,
        "certified_changing": 0,
        "eligibility": Counter(),
        "winners": Counter(),
        "fixed_candidates": list(sources.FAMILY[mode]),
        "comparisons": {},
        "scores": {},
        "reversal_witnesses": {},
    }


def add_cost(total, name, chosen, best, rows, word, vote):
    if name not in total:
        total[name] = {
            "wrong": 0,
            "ties": 0,
            "cost": [0, 0],
            "worst": [0, 0],
            "witness": None,
        }
    x = total[name]
    x["wrong"] += chosen not in best
    x["ties"] += len(vote) > 1
    lo, hi = gap(rows, chosen, best)
    x["cost"][0] += lo
    x["cost"][1] += hi
    if x["witness"] is None or lo > x["worst"][0]:
        x["witness"] = word
    x["worst"][0] = max(x["worst"][0], lo)
    x["worst"][1] = max(x["worst"][1], hi)


def groups(word, phase):
    yield phase
    yield "all"
    if w.flips(word) == 1:
        yield "single"
        if phase == "test":
            yield "test_single"


def summarize(metrics, labels, policies, rows, word, bits, cert, signs):
    truth = policies["full"]
    metrics["n"] += 1
    metrics["changing"] += bits > 0
    metrics["full_ties"] += len(truth) > 1
    metrics["winners"][labels[truth[0]] if len(truth) == 1 else "tie"] += 1
    if cert is not None:
        metrics["certified"] += 1
        metrics["certified_changing"] += bits > 0
        metrics["false_certificates"] += truth != (cert,)
        metrics["eligibility"][labels[cert]] += 1
    for pair, (diag, full) in signs.items():
        table = metrics["comparisons"].setdefault(pair, Counter())
        table[f"{diag:+d}/{full:+d}"] += 1
        if diag * full == -1 and pair not in metrics["reversal_witnesses"]:
            metrics["reversal_witnesses"][pair] = word
    for name, vote in policies.items():
        add_cost(metrics["scores"], name, vote[0], truth, rows, word, vote)
    for i, key in enumerate(labels):
        add_cost(metrics["scores"], key, i, truth, rows, word, (i,))


def conclusion(m):
    fixed = m["fixed_candidates"]
    point = m["scores"]
    for label, col in (("average", "cost"), ("minimax", "worst")):
        answer = ranking.choose([point[k][col] for k in fixed])
        m[label] = [fixed[v] for v in answer] if answer else ["unresolved"]
    m["reversed"] = sum(
        table.get("-1/+1", 0) + table.get("+1/-1", 0)
        for table in m["comparisons"].values()
    )
    require(
        m["false_certificates"] == 0 and m["n"] == sum(m["winners"].values()),
        "unsafe choice or missing word",
    )
    return m


def directions(bank, i):
    names = list(combinations(bank.keys, 2))
    signs = bank.pair_signs(i, 1)
    exact = bank.pair_signs(i, K)
    return {" vs ".join(k): (a, b) for k, a, b in zip(names, signs, exact, strict=True)}


def choose(bank, index, frozen):
    labels = bank.keys
    row = bank.by_word[index]
    cert = proof(row)
    printed = min(
        range(len(labels)), key=lambda i: bank.data["cases"][labels[i]]["printed_total"]
    )
    policies = {
        "printed": (printed,),
        "fit_constant": (labels.index(frozen["fixed"]),),
        **{key: bank.select(index, kind=forms.NAMES.index(key)) for key in BASE},
        "midpoint": bank.select(index, m=8),
        "fit": bank.select(index, m=frozen["numerator"]),
        "full": bank.select(index, kind=K),
    }
    require(tuple(policies) == RULES, "selection schema")
    return policies, cert


def detail(writer, word, bits, phase, votes, cert, rows, labels, signs):
    writer.writerow(
        [
            word,
            word % 256,
            word // 256,
            bits,
            phase,
            *(labels[votes[k][0]] for k in RULES),
            len(votes["full"]),
            "" if cert is None else labels[cert],
            sum(a * b == -1 for a, b in signs.values()),
            *(x for row in rows for x in row),
        ]
    )


def analyze(mode, root):
    sealed = fitting.verify_seal()["assignments"][mode]
    labels = sources.FAMILY[mode]
    columns = [
        "word",
        "A",
        "B",
        "flips",
        "phase",
        *RULES,
        "minimizers",
        "certified",
        REV,
    ]
    columns.extend(
        f"{label}_{name}_{bound}"
        for label in labels
        for bound in ("min", "max")
        for name in forms.NAMES
    )
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(columns)
    meta = {}
    counts = {p: initials(mode) for p in PHASES}
    coverage = bytearray(65536)
    examples = {}
    for phase in w.PARTS:
        data = ranking.Slice(mode, phase, root)
        if phase == "train":
            require(data.meta == sealed["source"], "training inputs changed")
        for i, word in enumerate(data.words):
            require(not coverage[word], "repeated word")
            coverage[word] = 1
            rows = data.by_word[i]
            bits = w.flips(word)
            votes, cert = choose(data, i, sealed["choice"])
            signs = directions(data, i)
            for group in groups(word, phase):
                summarize(counts[group], labels, votes, rows, word, bits, cert, signs)
            detail(writer, word, bits, phase, votes, cert, rows, labels, signs)
            if phase == "test":
                for category, hit in (
                    (
                        "single_reversal",
                        bits == 1 and any(a * b == -1 for a, b in signs.values()),
                    ),
                    ("miss", votes["fit"][0] not in votes["full"]),
                    (
                        "midpoint_only",
                        votes["fit"][0] not in votes["full"]
                        and votes["midpoint"][0] in votes["full"],
                    ),
                    (
                        "fit_only",
                        votes["midpoint"][0] not in votes["full"]
                        and votes["fit"][0] in votes["full"],
                    ),
                    ("uncertified", cert is None and bits > 0),
                    ("certified", cert is not None),
                ):
                    if hit and category not in examples:
                        examples[category] = word
        meta[phase] = {
            "source": data.meta,
            "fallbacks": data.fallbacks,
            "exact_values": len(data._exact),
        }
        print(
            mode,
            phase,
            "words",
            len(data.words),
            "exact calls",
            data.fallbacks,
            flush=True,
        )
    require(
        all(coverage)
        and counts["all"]["changing"] == 65280
        and counts["single"]["n"] == 2048,
        "frame size",
    )
    for name, obj in counts.items():
        conclusion(obj)
        print(
            mode,
            name,
            obj["n"],
            "strict reversals",
            obj["reversed"],
            "proofs",
            obj["certified"],
            "misses",
            [(k, v["wrong"]) for k, v in obj["scores"].items() if k != "full"],
            flush=True,
        )
    require(
        counts["train"]["scores"]["fit"]["cost"]
        == sealed["grid"][sealed["choice"]["numerator"]]["total"],
        "fit replay drift",
    )
    raw = out.getvalue().encode("ascii")
    return {
        "units_per_fF": SCALE,
        "cost": "excess joint model score",
        "plan": gates.PLAN,
        "registration": PLAN,
        "freeze": TRAINING_REVISION,
        "training": fitting.PIN,
        "model": "held-out synthetic input words on known extracted networks",
        "physical": False,
        "approved": False,
        "timing_or_energy_claim": False,
        "assignment": mode,
        "selected": sealed["choice"],
        "word_records_sha256": digest(raw),
        "metadata": meta,
        "slices": counts,
        "examples": examples,
        "forecasts_met": {
            "any_single_reversal": counts["single"]["reversed"] > 0,
            "majority_screen": 2 * counts["all"]["certified_changing"] > 65280,
        },
    }, raw


def deliver(mode, root, record):
    body, rows = analyze(mode, root)
    report = w.STORE / (mode + "-summary.json")
    csvfile = w.STORE / (mode + "-words.csv.gz")
    if record:
        require(not report.exists() and not csvfile.exists(), "output present")
        with report.open("xb") as f:
            f.write(formatted(body))
        with csvfile.open("xb") as f:
            f.write(gzip.compress(rows, compresslevel=6, mtime=0))
    require(
        report.read_bytes() == formatted(body)
        and gzip.decompress(csvfile.read_bytes()) == rows,
        "result changed",
    )
    print("Verified", mode, digest(report.read_bytes()), "HOLD")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("mode", choices=sources.FAMILY)
    args = cli.parse_args()
    deliver(args.mode, args.out, args.record)
