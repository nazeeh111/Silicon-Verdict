"""Package the 88 logic proofs, preserve 72 development reports, freeze held orders."""

import argparse
import itertools
import json
import os
import re
import subprocess
import zlib
from decimal import Decimal as D
from decimal import localcontext
from fractions import Fraction as Q

import design as d
import formal
import routes

HERE = d.HERE
ROOT = d.ROOT
NEED = d.need
M = d.METHODS
S = d.SEEDS
TRAIN = HERE / "train.json.z"
TABLES = HERE / "mapped.json.z"
CHOICES = HERE / "orders.json"


def pin():
    return {"source_plan": d.PIN, "protocol": d.PLAN}


def put(f, data, save):
    if save and not f.exists():
        with f.open("xb") as stream:
            stream.write(data)
    NEED(f.read_bytes() == data, "changed receipt " + str(f.name))


def package(f, body, save):
    if save and not f.exists():
        with f.open("xb") as stream:
            stream.write(zlib.compress(d.encode(body), 9))
    NEED(read(f) == body, "changed experiment data " + str(f.name))


def read(f):
    z = zlib.decompressobj()
    raw = z.decompress(f.read_bytes(), 15_000_000)
    NEED(z.eof and not z.unused_data, "damaged data")
    doc = json.loads(raw)
    NEED(d.encode(doc) == raw, "noncanonical data")
    return doc


def key(pair):
    a, b = pair
    return f"{a:02}-{b:02}"


def public_report(raw):
    # Host installation paths in source spans can identify a user. Rewrite
    # only the installation prefix. No parsing/reprinting of timing numbers.
    clean = re.sub(
        rb'(?<=["|])/(?:[^"|:\n]*/)?share/yosys/ice40/', b"YOSYS/ice40/", raw
    )
    NEED(routes.parse(clean) == routes.parse(raw), "timing changed during path removal")
    return clean


def pack_runs(pairs):
    runs = {}
    for (a, b), m, s in itertools.product(pairs, M, S):
        name = d.code(a, b, m)
        item = d.WORK / name
        raw = (item / f"seed-{s}.json").read_bytes()
        NEED(
            b"Program finished normally" in (item / f"seed-{s}.log").read_bytes(),
            "incomplete job",
        )
        # Store the sanitized report and separately bind the original bytes.
        digest = d.sha(raw)
        raw = public_report(raw)
        NEED(
            all(
                w not in raw
                for w in (b"/Users/", b"/home/", b"/private/", b"@gmail", b".work/")
            ),
            "private path",
        )
        cost, start, end = routes.parse(raw)
        runs[f"{name}-{s}"] = {
            "original_sha256": digest,
            "sha256": d.sha(raw),
            "text": raw.decode("ascii"),
            "period": str(cost),
            "start": start,
            "end": end,
            "elapsed_ms": int((item / f"seed-{s}.ms").read_text()),
            "map_sha256": d.sha((item / "map.json").read_bytes()),
        }
    return runs


def pack_logic():
    packed = {}
    for (a, b), m in itertools.product(d.draw(), M):
        name = d.code(a, b, m)
        dest = d.WORK / name
        # Fail on a stale RTL or mismatched compact netlist.
        data = d.prepare_one((a, b), m)
        rtl = d.rtl(a, b, m)
        NEED(not any(x in rtl for x in ("/Users/", "/home/", "/private/")), "path")
        out = (dest / "simulation.log").read_text().splitlines()
        NEED(out[0] == "PASS 2079", "simulation before freeze")
        packed[name] = {
            "graph": data,
            "logic": rtl,
            "serial_checked": 2079,
            "map_sha256": d.sha((dest / "map.json").read_bytes()),
        }
    return packed


def metrics(graphs, reference=False):
    expected = {d.code(*pair, m) for pair in d.draw() for m in M}
    NEED(set(graphs) == expected, "graph coverage")
    binary = d.WORK / "independent"
    if reference:
        d.WORK.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                os.environ.get("CC", "cc"),
                "-std=c99",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                str(HERE / "reference.c"),
                "-o",
                str(binary),
            ],
            check=True,
            timeout=150,
        )
    report = {}
    for pair in d.draw():
        truth = formal.digest(formal.expected(*pair))
        if reference:
            raw = subprocess.run(
                [str(binary), *map(str, pair)],
                capture_output=True,
                check=True,
                timeout=90,
            ).stdout
            NEED(
                len(raw) == 12 * (1 << 17) and d.sha(raw) == truth,
                "independent enumerator",
            )
        block = {}
        for m in M:
            name = d.code(*pair, m)
            rec = graphs[name]
            NEED(
                rec["logic"] == d.rtl(*pair, m) and rec["serial_checked"] == 2079,
                "RTL or register stimulus",
            )
            row = formal.verify(rec["graph"], *pair)
            NEED(row["truth_sha256"] == truth, "mapped result")
            row["map_sha256"] = rec["map_sha256"]
            block[m] = row
        report[key(pair)] = block
        print(key(pair), truth[:12], "exhaustive", flush=True)
    return report


def prices(pairs, raw, metric):
    results = {}
    for pair in pairs:
        block = {}
        for m in M:
            samples = []
            for s in S:
                name = d.code(*pair, m)
                r = raw[f"{name}-{s}"]
                body = r["text"].encode("ascii")
                cost, start, end = routes.parse(body)
                NEED(
                    cost == Q(r["period"]) and d.sha(body) == r["sha256"],
                    "route digest",
                )
                NEED(
                    (start, end) == (r["start"], r["end"])
                    and type(r["elapsed_ms"]) is int
                    and r["elapsed_ms"] >= 0,
                    "timing metadata",
                )
                NEED(
                    r["map_sha256"] == metric[key(pair)][m]["map_sha256"],
                    "mapping mismatch",
                )
                samples.append(cost)
            block[m] = samples
        results[key(pair)] = block
    NEED(len(raw) == len(pairs) * len(M) * len(S), "route count")
    return results


def rate(row):
    def cross(a, b):
        delta = [row[a][k] - row[b][k] for k in ("lut", "carry", "depth")]
        return min(delta) < 0 < max(delta)

    return sum(cross(*pair) for pair in itertools.combinations(M, 2))


def split(metric):
    pairs = d.draw()
    ranked = sorted(pairs[14:], key=lambda pair: -rate(metric[key(pair)]))
    return {
        "development": pairs[:6],
        "reference": pairs[6:14],
        "challenge": ranked[:4],
        "not_routed": ranked[4:],
    }


def solve(matrix, rhs):
    n = len(rhs)
    augmented = [[*line, y] for line, y in zip(matrix, rhs, strict=True)]
    # Unit ridge makes this system positive definite.
    for k in range(n):
        factor = augmented[k][k]
        NEED(factor > 0, "normal equations")
        augmented[k] = [x / factor for x in augmented[k]]
        for i in range(n):
            if i == k:
                continue
            r = augmented[i][k]
            augmented[i] = [
                a - r * b for a, b in zip(augmented[i], augmented[k], strict=True)
            ]
    return [row[-1] for row in augmented]


def decimal(x):
    return D(x.numerator) / D(x.denominator)


def feature(row, m):
    return [
        (D(row[m][v] + 1) / D(row["Direct"][v] + 1)).ln()
        for v in ("depth", "lut", "carry")
    ] + [D(int(x == m)) for x in M[1:]]


def prediction(metric, training):
    data = split(metric)
    sizes = {k: [key(p) for p in v] for k, v in data.items()}
    NEED(list(training) == sizes["development"], "wrong training set")
    with localcontext() as ctx:
        ctx.prec = 48

        def pr(x):
            return str(x.quantize(D("1e-20")))

        h = [[D(int(i == j)) for j in range(6)] for i in range(6)]
        g = [D(0)] * 6
        priority = {m: [Q(0)] * len(S) for m in M}
        for label, prices_by_name in training.items():
            for m, values in prices_by_name.items():
                x = feature(metric[label], m)
                residual = (
                    decimal(max(values) / max(prices_by_name["Direct"])).ln() - x[0]
                )
                for i in range(6):
                    g[i] += x[i] * residual
                    for j in range(6):
                        h[i][j] += x[i] * x[j]
                for i, f in enumerate(values):
                    priority[m][i] += f / max(values) / len(training)
        weights = solve(h, g)
        priorities = {m: sorted(S, key=lambda s: -priority[m][S.index(s)]) for m in M}
        panels = {}
        for label in sizes["reference"] + sizes["challenge"]:
            row = metric[label]
            inputs = {m: feature(row, m) for m in M}

            def estimate(m, inputs=inputs):
                x = inputs[m]
                return x[0] + sum(a * b for a, b in zip(x, weights, strict=True))

            ordered = sorted(M, key=estimate)
            panels[label] = {
                "features": {m: list(map(pr, x)) for m, x in inputs.items()},
                "log_period_relative_to_Direct": {m: pr(estimate(m)) for m in M},
                "order": {
                    "direct": list(M),
                    "fold": [M[1], M[0], *M[2:]],
                    "lut": sorted(M, key=lambda m: row[m]["lut"]),
                    "depth": sorted(M, key=lambda m: row[m]["depth"]),
                    "residual": ordered,
                    "residual_seed": ordered,
                },
            }
        return {
            **pin(),
            "split": sizes,
            "map": metric,
            "competing_order_pairs": {
                label: rate(row) for label, row in metric.items()
            },
            "coefficients": list(map(pr, weights)),
            "seed_fractions": {m: list(map(str, v)) for m, v in priority.items()},
            "seed_order": priorities,
            "declared_seeds": list(S),
            "panels": panels,
            "mapped_archive_sha256": d.sha(TABLES.read_bytes()),
            "development_sha256": d.sha(TRAIN.read_bytes()),
            "trial": "UP5K SG48. Computational placement estimates only.",
            "timing_jobs": 72,
            "assessment_jobs_seen": 0,
            "device_measurements": 0,
        }


def check(reference=False):
    tables = metrics(read(TABLES), reference)
    values = prices(d.draw()[:6], read(TRAIN), tables)
    report = prediction(tables, values)
    NEED(d.encode(report) == CHOICES.read_bytes(), "orders changed")
    return report


def approved():
    report = check()
    chosen = split(report["map"])
    head = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    for path in (
        TRAIN,
        TABLES,
        CHOICES,
        HERE / "protocol.md",
        HERE / "design.py",
        HERE / "freeze.py",
        HERE / "routes.py",
    ):
        NEED(
            path.read_bytes()
            == subprocess.check_output(
                ["git", "show", head + ":" + path.relative_to(ROOT).as_posix()],
                cwd=ROOT,
            ),
            "uncommitted selection inputs",
        )
    return chosen["reference"] + chosen["challenge"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--seal", action="store_true")
    cli.add_argument("--reference", action="store_true")
    args = cli.parse_args()
    if args.seal:
        need_empty = [
            d.WORK / d.code(*pair, m) / f"seed-{s}.json"
            for pair, m, s in itertools.product(d.draw()[6:], M, S)
        ]
        NEED(not any(p.exists() for p in need_empty), "assessment already started")
        package(TABLES, pack_logic(), True)
        package(TRAIN, pack_runs(d.draw()[:6]), True)
        tables = metrics(read(TABLES), True)
        values = prices(d.draw()[:6], read(TRAIN), tables)
        put(CHOICES, d.encode(prediction(tables, values)), True)
    else:
        check(args.reference)
    print("88 mapped equivalence proofs and 72 development timings verified.")
    print("Orders", d.sha(CHOICES.read_bytes()))
