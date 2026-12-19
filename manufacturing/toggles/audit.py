"""Check the published elections from integer intervals without EDA or scorer code.

This verifies a particular record. It refuses even a mathematically ambiguous
comparison. Regenerate the inputs separately or use the routed-gate replay.
"""

import argparse
import csv
import gzip
import hashlib
import io
import itertools
import json
import struct
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "records"
REGISTER = "0af86a13708027e919effa87b535522858944bf0"
TRAIN = "f5bd5b4a46f248a0abb6d4d14c1ea1650d653f54"
TRAIN_HASH = "d312b90c02f4221722debe8556be2d0afd801194180958e16e3eb230eb37af66"
PINS = {
    "four": "f263ed4e85a8a13486f74c8b1d9fb440443ab1bf5e3384a589c25d91217e3b36",
    "exchange4": "c4ebd2cfe676216c20607412b7b34d75716f41020a636f9c49aa5fda4e4e5531",
}
CANDIDATES = {"four": ["210", "285", "325"], "exchange4": ["prior", "revised"]}
KINDS = ["incident", "diagonal", "ground", "lower", "upper", "full"]
RULES = [
    "printed",
    "fit_constant",
    "incident",
    "diagonal",
    "ground",
    "lower",
    "upper",
    "midpoint",
    "fit",
    "full",
]
HEADER = [
    "word",
    "A",
    "B",
    "flips",
    "phase",
    *RULES,
    "minimizers",
    "certified",
    "diagonal_reversals",
]
SCALE = 500_000_000_000_000


def ensure(condition, message):
    if not condition:
        raise ValueError(message)


def hashbytes(b):
    return hashlib.sha256(b).hexdigest()


def history():
    """When Git is present, check the registration and freeze in their own trees."""

    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=HERE)

    git("merge-base", "--is-ancestor", REGISTER, TRAIN)
    git("merge-base", "--is-ancestor", TRAIN, "HEAD")
    for pin, names in [
        (REGISTER, ["plan.md"]),
        (
            TRAIN,
            [
                "plan.md",
                "records/training.json",
                "records/four.json.gz",
                "records/exchange4.json.gz",
                "census.cpp",
                "workload.py",
                "forms.py",
                "ranking.py",
                "sources.py",
                "fitting.py",
                "snapshot.sv",
            ],
        ),
    ]:
        for name in names:
            ensure(
                git("show", pin + ":manufacturing/toggles/" + name)
                == (HERE / name).read_bytes(),
                "changed since freeze " + name,
            )
        prior = git("ls-tree", "-r", "--name-only", pin, "--", "records/").decode()
        ensure(
            all(
                "-words.csv" not in p and "-summary.json" not in p
                for p in prior.splitlines()
            ),
            "outcome present before scoring",
        )
    print("Registration and training trees matched", REGISTER, TRAIN)


def records(k):
    raw = (DATA / "training.json").read_bytes()
    ensure(hashbytes(raw) == TRAIN_HASH, "unrecognized policy freeze")
    trained = json.loads(raw)
    raw = (DATA / (k + "-summary.json")).read_bytes()
    ensure(hashbytes(raw) == PINS[k], "unrecognized report " + k)
    doc = json.loads(raw)
    model = gzip.decompress((DATA / (k + ".json.gz")).read_bytes())
    case = json.loads(model)
    ensure(
        hashbytes(model) == doc["metadata"]["test"]["source"][CANDIDATES[k][0]]["model"]
        and case["assignment"] == doc["assignment"] == k
        and case["plan"]
        == trained["plan"]
        == doc["plan"]
        == hashbytes((HERE / "plan.md").read_bytes()),
        "wrong input",
    )
    ensure(
        trained["holdout_labels"] == 0
        and doc["units_per_fF"] == SCALE
        and doc["training"] == TRAIN_HASH
        and doc["freeze"] == TRAIN
        and doc["registration"] == REGISTER
        and doc["approved"]
        is doc["physical"]
        is doc["timing_or_energy_claim"]
        is False,
        "scope",
    )
    train = trained["assignments"][k]
    ensure(
        doc["metadata"]["train"]["source"] == train["source"]
        and doc["selected"] == train["choice"],
        "changed policy",
    )
    raw = gzip.decompress((DATA / (k + "-words.csv.gz")).read_bytes())
    ensure(hashbytes(raw) == doc["word_records_sha256"], "unrecognized elections " + k)
    lines = csv.reader(
        io.TextIOWrapper(io.BytesIO(raw), encoding="ascii", newline=""), strict=True
    )
    cols = [
        f"{q}_{t}_{ext}" for q in CANDIDATES[k] for ext in ("min", "max") for t in KINDS
    ]
    ensure(next(lines) == HEADER + cols, "field order")
    return case, train, doc, lines


def sign(x, y):
    if x[0] > y[1]:
        return 1
    if x[1] < y[0]:
        return -1
    ensure(x[0] == x[1] == y[0] == y[1], "unresolved order")
    return 0


def winners(bounds):
    ensure(bounds and all(a <= b for a, b in bounds), "missing or inverted interval")
    best = min(range(len(bounds)), key=bounds.__getitem__)
    return tuple(
        i for i, b in enumerate(bounds) if i == best or sign(b, bounds[best]) == 0
    )


def interval_proof(envelopes):
    ensure(
        len(envelopes) >= 2 and all(0 <= a <= b for a, b in envelopes),
        "invalid screening range",
    )
    for i, (a, b) in enumerate(envelopes):
        if b < min(v[0] for j, v in enumerate(envelopes) if j != i):
            return i
    return None


def blend(l, u, m):
    return [
        ((16 - m) * a + m * c, (16 - m) * b + m * d)
        for (a, b), (c, d) in zip(l, u, strict=True)
    ]


def vote(ranges, selection, printed):
    for cells in ranges.values():
        ensure(all(0 <= x <= y < 2**63 for x, y in cells), "inverted interval")
    low, high, truth = ranges["lower"], ranges["upper"], ranges["full"]
    for (a, b), (c, d), (e, f) in zip(low, truth, high, strict=True):
        ensure(a <= d and c <= f, "impossible enclosure")
    verdict = {p: winners(v) for p, v in ranges.items()}
    verdict["midpoint"] = winners(blend(low, high, 8))
    verdict["fit"] = winners(blend(low, high, selection["numerator"]))
    verdict["fit_constant"] = (selection["fixed"],)
    verdict["printed"] = (printed,)
    cert = interval_proof([(lb[0], ub[1]) for lb, ub in zip(low, high, strict=True)])
    ensure(cert is None or verdict["full"] == (cert,), "false screening decision")
    return verdict, cert


def control(a, b):
    w = a + 256 * b
    train = hashlib.sha256(f"sv-joint|{w}".encode()).hexdigest()[0] in "0123"
    return w, "train" if train else "test", (b ^ ((a * 21 + b * 25) & 255)).bit_count()


def debit(q, chosen, best):
    if chosen in best:
        return (0, 0)
    l, h = q[chosen]
    a, b = q[best[0]]
    ensure(l > b, "no strict price for an incorrect decision")
    return l - b, h - a


def tally():
    return {"total": [0, 0], "wrong": 0, "choices": hashlib.sha256()}


def accumulate(counter, choice, truth, scores):
    counter["choices"].update(bytes([choice]))
    counter["wrong"] += choice not in truth
    if choice not in truth:
        lo, hi = debit(scores, choice, truth)
        counter["total"][0] += lo
        counter["total"][1] += hi


def verify_training(train, labels, grid, fixed, count, ties):
    """Independently select the first minimum against training data only."""

    def result(entries):
        return [{**e, "choices": e["choices"].hexdigest()} for e in entries]

    ensure(
        train["training_words"] == count == 16568 and train["full_ties"] == ties,
        "training population",
    )
    ensure(
        result(grid) == train["grid"] and result(fixed) == train["fixed"],
        "training votes or losses",
    )
    weights = list(winners([m["total"] for m in grid]))
    constants = [labels[k] for k in winners([v["total"] for v in fixed])]
    ensure(
        weights == train["best_numerators"] and constants == train["best_fixed"],
        "unreproduced optimum",
    )
    ensure(
        train["choice"]
        == {"denominator": 16, "fixed": constants[0], "numerator": weights[0]},
        "incorrect training tiebreak",
    )


def verify(k):
    case, train, report, lines = records(k)
    labels = CANDIDATES[k]
    chosen = dict(train["choice"])
    chosen["fixed"] = labels.index(chosen["fixed"])
    cheapest = min(
        range(len(labels)), key=lambda i: case["cases"][labels[i]]["printed_total"]
    )
    ensure(
        labels == train["ordered_keys"] and chosen["denominator"] == 16,
        "training choices",
    )
    groups = report["slices"]
    blocks = {part: [hashlib.sha256() for _ in labels] for part in ("train", "test")}
    grid = [dict(tally(), numerator=m, ties=0) for m in range(17)]
    fixed = [tally() for _ in labels]
    train_count = train_ties = 0
    competing = {}
    pairs = list(itertools.combinations(range(len(labels)), 2))
    bins = {s: {r: [0, 0, 0, 0, 0, 0, None] for r in [*RULES, *labels]} for s in groups}
    original = {s: dict(m["winners"]) for s, m in groups.items()}
    expected = {
        s: [
            m["n"],
            m["changing"],
            m["full_ties"],
            m["certified"],
            m["certified_changing"],
            m["reversed"],
        ]
        for s, m in groups.items()
    }
    hits = {s: 0 for s in groups}
    distinct = {s: 0 for s in groups}
    allwords = [control(w & 255, w >> 8) for w in range(65536)]
    allwords.sort(key=lambda x: x[1] == "test")
    for (word, phase, flips), row in zip(allwords, lines, strict=True):
        ensure(
            row[:5] == [str(word), str(word & 255), str(word >> 8), str(flips), phase],
            "invalid word, order or partition",
        )
        lohi = list(map(int, row[len(HEADER) :]))
        ensure(len(lohi) == 12 * len(labels), "missing score")
        ensure((not any(lohi)) == (flips == 0), "zero-launch control")
        for i, sha in enumerate(blocks[phase]):
            sha.update(struct.pack("<12q", *lohi[12 * i : 12 * i + 12]))
        cols = {
            t: list(zip(lohi[i::12], lohi[i + 6 :: 12], strict=True))
            for i, t in enumerate(KINDS)
        }
        votes, cert = vote(cols, chosen, cheapest)
        q = cols["full"]
        truth = votes["full"]
        ensure(
            row[5:15] == [labels[votes[x][0]] for x in RULES]
            and int(row[15]) == len(truth)
            and row[16] == ("" if cert is None else labels[cert]),
            "misstated election",
        )
        if phase == "train":
            train_count += 1
            train_ties += len(truth) > 1
            for m, entry in enumerate(grid):
                vote_set = winners(blend(cols["lower"], cols["upper"], m))
                entry["ties"] += len(vote_set) > 1
                accumulate(entry, vote_set[0], truth, q)
            for i, entry in enumerate(fixed):
                accumulate(entry, i, truth, q)
        comparisons = []
        for i, j in pairs:
            d = sign(cols["diagonal"][i], cols["diagonal"][j])
            f = sign(q[i], q[j])
            comparisons.append(
                (labels[i] + " vs " + labels[j], f"{d:+d}/{f:+d}", d * f == -1)
            )
        n = sum(int(item[2]) for item in comparisons)
        ensure(str(n) == row[17], "wrong count of reversals")
        active = [phase, "all"]
        if flips == 1:
            active.append("single")
            if phase == "test":
                active.append("test_single")
        for i, name in enumerate(labels):
            votes[name] = (i,)
        values = [
            (name, int(v[0] not in truth), int(len(v) > 1), *debit(q, v[0], truth))
            for name, v in votes.items()
        ]
        for s in active:
            t = groups[s]
            original[s][labels[truth[0]] if len(truth) == 1 else "tie"] -= 1
            if cert is not None:
                t["eligibility"][labels[cert]] -= 1
            for j, a in enumerate(
                (
                    1,
                    int(flips > 0),
                    int(len(truth) > 1),
                    int(cert is not None),
                    int(cert is not None and flips > 0),
                    n,
                )
            ):
                expected[s][j] -= a
            for name, channel, reverse in comparisons:
                t["comparisons"][name][channel] -= 1
                if reverse and name not in t.setdefault("_seen", set()):
                    ensure(
                        word == t["reversal_witnesses"][name], "wrong reversal example"
                    )
                    t["_seen"].add(name)
            distinct[s] += int(n > 0)
            hits[s] += int(n > 0 and votes["diagonal"][0] in truth)
            for name, wrong, tied, l, h in values:
                entry = bins[s][name]
                if h > 0 and h >= t["scores"][name]["worst"][0]:
                    competing.setdefault(s + "/" + name, []).append(word)
                entry[0] += wrong
                entry[1] += tied
                entry[2] += l
                entry[3] += h
                if l > entry[4] or entry[6] is None:
                    entry[4] = l
                    entry[6] = word
                entry[5] = max(entry[5], h)
    verify_training(train, labels, grid, fixed, train_count, train_ties)
    print(
        k,
        "positive worst-regret intervals with multiple candidates",
        {n: v for n, v in competing.items() if len(v) > 1},
        flush=True,
    )
    for phase, hs in blocks.items():
        m = report["metadata"][phase]
        ensure(
            m["fallbacks"] == m["exact_values"] == 0,
            "supplementary exact values needed",
        )
        for j, h in enumerate(hs):
            ensure(
                h.hexdigest() == m["source"][labels[j]]["digest"], "raw interval digest"
            )
    for s, t in groups.items():
        ensure(
            not any(expected[s])
            and not any(original[s].values())
            and not any(t["eligibility"].values())
            and t["false_certificates"] == 0,
            "wrong counts",
        )
        ensure(
            all(not any(c.values()) for c in t["comparisons"].values()),
            "wrong direction table",
        )
        for name, v in t["scores"].items():
            ensure(
                bins[s][name]
                == [v["wrong"], v["ties"], *v["cost"], *v["worst"], v["witness"]],
                "wrong regret " + name,
            )
        for opt, field in (("average", "cost"), ("minimax", "worst")):
            ids = winners([t["scores"][a][field] for a in labels])
            ensure(t[opt] == [labels[i] for i in ids], "wrong fixed selection")
    ensure(
        report["forecasts_met"]
        == {
            "any_single_reversal": groups["single"]["reversed"] > 0,
            "majority_screen": groups["all"]["certified_changing"] > 32640,
        },
        "forecast",
    )
    print(k, "checked 65536 words, 17 training paths, every sign, decision and regret")
    print("Words with a reversal", distinct, "of which diagonal still optimal", hits)
    return distinct, hits


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--history", action="store_true")
    opt = p.parse_args()
    if opt.history:
        history()
    for layout in CANDIDATES:
        verify(layout)
    print("HOLD. Simulated scores only.")
