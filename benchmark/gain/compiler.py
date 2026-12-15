"""Train the second-mapping estimator and publish the unseen tasks before EDA."""

import argparse
import csv
import itertools
import json
import math
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "unmapped"))
import rewrite as r
from rewrite import encoded, hashfile, require, sha

PROTOCOL = "ed9bd6dc252714e865dd8233bafd2bca11eec4c3ca97c101ccfe907f927419e1"
TRAIN = (
    (
        "unmapped/records/issued.json",
        "5bab40b83574321f5948c871b57a8cc5dcf6317fe2afe9e6cc119b75a76d69f6",
        "unmapped/records/outcomes.csv",
        "2fc9b35fd45c19ced4e6454b032904df154072aacf9b8ee8818611a9c467f800",
    ),
    (
        "budget/records/programs.json",
        "bcdd00c31d8fe5251d4dded85c24499d76481c0458496efa4fe64b3dd4f17de5",
        "budget/records/blue/repeat/complete.csv",
        "5262e72ee9b1a04add28f4261ca6109eb56ffd20feeae0e3dd328772dec2827b",
    ),
)
METHODS = (
    "direct",
    "binary",
    "signed",
    "skew",
    "shared",
    "joint",
    "analytic",
    "learned",
    "split",
)
OPTIONS = ("analytic", "learned", "joint", "binary", "shared", "split")
FALLBACK = ("joint", "binary", "shared", "direct")
FRAME = {f"k{x}x{y}": (x, y) for x, y in itertools.combinations(range(65, 96, 2), 2)}
ROOT = HERE / "records"
PROGRAMS = ROOT / "programs.json"
TRAINING = ROOT / "training.json"
REGISTER = "d03983e27346ad16befd7b118317b6f0c4fb59360e016ad870a0cd0aae354b0b"


def panel():
    require(hashfile(HERE / "plan.md") == PROTOCOL and len(FRAME) == 120, "protocol")
    return sorted(FRAME, key=lambda k: sha(("sv-gain-v1|" + k).encode()))[:32]


def split(x, y):
    require(65 <= x < y <= 95 and (x & y & 1), "split domain")
    rows = list(r.code(x - 64, y - 64, "signed"))
    last = len(rows) + 1
    rows.extend([("+", 0, 1), ("<<", last + 1, 6), ("+", last, last + 2)])
    require(r.exact(rows) == (x, y), "factorization")
    return rows


def transform(features, baseline):
    require(
        len(features) == len(baseline) == 11 and baseline[0] > 0, "structural input"
    )
    prior = max(0, 100 * (baseline[0] - features[0]) / baseline[0])
    diff = [
        min(2, max(-2, (x - y) / (1 + y)))
        for x, y in zip(features, baseline, strict=True)
    ]
    return prior, [1, *diff, *(x * x for x in diff)]


def training():
    entries = []
    cases = set()
    for f, h, c, k in TRAIN:
        book, table = HERE.parent / f, HERE.parent / c
        require((hashfile(book), hashfile(table)) == (h, k), "training source changed")
        tasks = json.loads(book.read_bytes())["programs"]
        require(not cases.intersection(tasks), "overlap")
        cases.update(tasks)
        with table.open(newline="") as stream:
            data = list(csv.DictReader(stream))
        rows = {(v["task"], v["method"]): v for v in data}
        require(len(rows) == len(data) == len(tasks) * 9, "training rows")
        for t, models in sorted(tasks.items()):
            x, y = map(int, t[1:].split("x"))
            require(33 <= x < y <= 63 and x % 2 == y % 2 == 1, "old coefficients")

            def read(m, task=t, tbl=rows, sources=models, first=x, second=y):
                prog = sources[m]
                obj = r.Program(first, second, prog["ops"])
                record = tbl[task, m]
                require(
                    prog["source"] == record["rtl"] == sha(obj.render().encode()),
                    "training RTL",
                )
                target = int(record["target"])
                require(
                    target == max(int(record["left"]), int(record["right"]))
                    and target > 0,
                    "qualified response",
                )
                return (
                    prog["source"],
                    r.features(obj.ops),
                    int(record["mapped_fs"]),
                    target,
                )

            source, b, m0, t0 = read("signed")
            seen = {source}
            for method in OPTIONS[:-1]:
                tag, a, m1, t1 = read(method)
                if tag in seen:
                    continue
                seen.add(tag)
                entries.append(
                    {
                        "task": t,
                        "partner": method,
                        "source": tag,
                        "signed": source,
                        "features": [list(a), list(b)],
                        "mapped": [m1, m0],
                        "routed": [t1, t0],
                        "gain": round(100 * (t0 - t1) / t0 if m1 < m0 else 0, 12),
                    }
                )
    require(
        len(cases) == 120 and not cases.intersection(FRAME), "coefficient separation"
    )
    return entries


def dot(a, b):
    return math.fsum(x * y for x, y in zip(a, b, strict=True))


def fit(rows):
    design = []
    response = []
    for row in rows:
        prior, z = transform(*row["features"])
        design.append(z)
        response.append(row["gain"] - prior)
    cols = list(zip(*design, strict=True))
    gram = [
        [dot(x, y) + (16 if i == j and i > 0 else 0) for j, y in enumerate(cols)]
        for i, x in enumerate(cols)
    ]
    objective = [dot(x, response) for x in cols]
    matrix = [[*x, y] for x, y in zip(gram, objective, strict=True)]
    for j, line in enumerate(matrix):
        d = line[j]
        require(d > 0 and math.isfinite(d), "positive definite system")
        pivot = [v / d for v in line]
        matrix[j] = pivot
        for i, current in enumerate(matrix):
            if i != j:
                matrix[i] = [
                    v - current[j] * w for v, w in zip(current, pivot, strict=True)
                ]
    beta = [round(z[-1], 12) for z in matrix]
    error = max(abs(dot(x, beta) - y) for x, y in zip(gram, objective, strict=True))
    require(
        len(beta) == 23 and error <= 1e-9 * max(1, *map(abs, objective)),
        "ridge residual",
    )
    return beta


def candidate(x, y, method, search):
    if method == "split":
        return split(x, y)
    if method in search:
        return r.source(x, y, search[method]["parameter"])
    return r.code(x, y, method)


def decisions(models, beta):
    signed = models["signed"]
    reference = r.features(signed["ops"])
    seen = {signed["source"]}
    scores = {}
    for method in OPTIONS:
        obj = models[method]
        src = obj["source"]
        if src in seen:
            continue
        seen.add(src)
        a = r.features(obj["ops"])
        prior, z = transform(a, reference)
        scores[method] = {
            "prior": round(1e6 * prior),
            "corrected": round(1e6 * (prior + dot(z, beta))),
            "features": list(a),
        }
    require(scores, "no different candidate")
    partner = next(m for m in FALLBACK if models[m]["source"] != signed["source"])
    picks = {"conventional": partner}
    for name in ("analytic", "learned", "split"):
        picks[name] = partner if models[name]["source"] == signed["source"] else name
    for criterion in ("prior", "corrected"):
        picks[criterion] = max(scores, key=lambda m, k=criterion: scores[m][k])
    require(
        all(models[n]["source"] != signed["source"] for n in picks.values()),
        "aliased decision",
    )
    return {"scores": scores, "partners": picks}


def new_case(task, old, exhaustive):
    x, y = FRAME[task]
    search = r.select(x, y, old)
    models = {}
    for method in METHODS:
        p = r.Program(x, y, candidate(x, y, method, search["choice"]))
        if exhaustive:
            p.exhaustive()
        models[method] = {
            "source": sha(p.render().encode()),
            "ops": [list(z) for z in p.ops],
            "adders": p.adders,
        }
    return models, search


def create(exhaustive=True):
    rows = training()
    beta = fit(rows)
    old = r.fit()
    book = {
        "schema": "sv-second-source-1",
        "protocol": PROTOCOL,
        "training": sha(encoded(rows)),
        "frame": panel(),
        "physical": False,
        "approved": False,
        "programs": {},
        "choices": {},
        "prior_compiler": old,
        "beta": beta,
        "selection": {},
        "methods": list(METHODS),
    }
    for t in book["frame"]:
        programs, record = new_case(t, old, exhaustive)
        book["programs"][t] = programs
        book["selection"][t] = record
        book["choices"][t] = decisions(programs, beta)
        print(t, book["choices"][t]["partners"], flush=True)
    return book, rows


def load():
    require(hashfile(PROGRAMS) == REGISTER, "unrecognized registration")
    book = json.loads(PROGRAMS.read_bytes())
    entries = training()
    require(
        encoded(entries) == TRAINING.read_bytes()
        and book["training"] == hashfile(TRAINING)
        and book["beta"] == fit(entries)
        and book["frame"] == panel()
        and book["protocol"] == PROTOCOL
        and book["physical"] is book["approved"] is False
        and book["methods"] == list(METHODS)
        and book["prior_compiler"] == r.fit(),
        "wrong training or scope",
    )
    for t in panel():
        models = book["programs"][t]
        x, y = FRAME[t]
        require(
            set(models) == set(METHODS)
            and decisions(models, book["beta"]) == book["choices"][t],
            "altered decision",
        )
        for m, info in models.items():
            ops = candidate(x, y, m, book["selection"][t]["choice"])
            design = r.Program(x, y, ops)
            require(
                info["ops"] == [list(a) for a in ops]
                and info["adders"] == design.adders
                and info["source"] == sha(design.render().encode()),
                "different program",
            )
    return book


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--generate", action="store_true")
    cli.add_argument("--issue", action="store_true")
    args = cli.parse_args()
    if args.issue:
        require(REGISTER is None, "sealed")
        book, rows = create()
        ROOT.mkdir(exist_ok=True)
        for path, body in ((PROGRAMS, book), (TRAINING, rows)):
            with path.open("xb") as out:
                out.write(encoded(body))
    else:
        book = load()
        if args.generate:
            raw, rows = create()
            require(book == raw and encoded(rows) == TRAINING.read_bytes(), "replay")
    print(
        len(book["frame"]),
        "functions",
        len(json.loads(TRAINING.read_bytes())),
        "training examples",
        Counter(c["partners"]["corrected"] for c in book["choices"].values()),
    )
    print("REGISTER", hashfile(PROGRAMS))
