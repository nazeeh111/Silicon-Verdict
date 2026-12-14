"""Exact input-pair coverage of individual maximum setup rows."""

import argparse
import csv
import gzip
import io
import json
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

from asic.recurrence import archives
from benchmark.product import evidence, issue, rank
from benchmark.product import io as raw
from benchmark.product.sources import DATA, LABELS, WORK, dump, need, put, sha

from . import net, pairs, solver

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "records"
PLAN = "73e06927076b7441680a41f78ef0242f5bdd628195de2cc34e1c0d2e202c310b"
PINS = {
    "placed": "5119687dda7f95ef3087953b232822af9889bb709271ec8202611fa3fae41aef",
    "mapped": "aecd9f518a438b214d068692459e3a17a54063a01369664752f09760575bb5e8",
}
REASONS = (
    "feedback_direction",
    "feedback_equal",
    "programmable_direction",
    "programmable_equal",
    "single_direction",
    "single_equal",
    "single_stable",
)
RULES = ("feedback_equal", "programmable_equal", "single_stable")


def archive(stage, fetch=False):
    key = "screen" if stage == "mapped" else "route"
    return archives.raw(evidence.receipt(key), "products-" + key, fetch)


def recover(stage, files, label):
    m, contents = raw.decode(
        stage, label, files[evidence.PREFIX + raw.filename(stage, label)]
    )
    need(m["success"] and m["source"] == issue.check()["source"][label], "layout trace")
    return contents


def label_records(stage, label, folder, data, summary):
    results = []
    runs = []
    for side in ["ideal"] if stage == "mapped" else rank.SIDES:
        ideal = side == "ideal"
        prefix = "" if ideal else side + "/"
        design = summary if ideal else summary["sides"][side]
        model = data[prefix + ("net.v" if ideal else "routed.v")]
        need(
            sha(model.encode()) == design["map" if ideal else "net_sha256"],
            "reported gates " + label,
        )
        circuit = net.Isolated(model)
        queries = []
        cases = {}
        eligible = ideal or not design["issues"]
        for corner in ["tt"] if ideal else rank.VIEWS:
            metric = design["ideal"] if ideal else design["views"][corner]
            limits = metric["setup"]
            text = data[prefix + corner + "-max.rpt"]
            for path in circuit.paths(text):
                b = path["bit"]
                launch = circuit.launch[path["launch"]]
                need(launch == limits[b][1], "different launch")
                key = sha(dump(path))
                if key not in cases:
                    counts = pairs.counts(
                        path,
                        circuit.values,
                        circuit.second,
                        circuit.stability(path["launch"]),
                    )
                    cases[key] = len(queries)
                    queries.append({"spec": path, "counts": counts})
                j = cases[key]
                period = 20000000 - limits[b][0]
                need(period <= metric["period_fs"], "period maximum")
                results.append(
                    {
                        "method": label,
                        "orientation": side,
                        "view": corner,
                        "bit": b,
                        "launch": launch,
                        "requirement_fs": period,
                        "included_in_comparison": eligible,
                        "qualified_placement": not ideal and eligible,
                        "limit_violations": metric["limit_violations"],
                        "limiting": period == metric["period_fs"],
                        "test": j,
                        "path": key,
                    }
                )
        cert = solver.query(circuit, queries, folder / label / side)
        calls = {
            "label": label,
            "orientation": side,
            "gates": len(circuit.gates),
            "circuit": sha(model.encode()),
            "certificate": cert,
            "tests": queries,
        }
        runs.append(calls)
    return results, runs


def make(stage, fetch=False):
    if fetch:
        from benchmark.product import asic

        asic.flow.pdk(True)
    files = archive(stage, fetch)
    summary = evidence.read(
        stage, prior=evidence.load(issue.BEFORE) if stage == "placed" else None
    )
    WORK.mkdir(exist_ok=True, parents=True)
    # Keep each solver transcript under the project build folder for diagnosis.
    d = tempfile.mkdtemp(prefix="queries-", dir=WORK)
    print("SAT transcripts", d, flush=True)

    def analyze(label):
        out = label_records(
            stage, label, Path(d), recover(stage, files, label), summary[label]
        )
        print(
            label,
            len(out[0]),
            [k["certificate"]["coverage"] for k in out[1]],
            flush=True,
        )
        return out

    with ThreadPoolExecutor(max_workers=2) as pool:
        by_label = list(pool.map(analyze, LABELS))
    return {
        "schema": "sv-products-coverage-1",
        "plan": PLAN,
        "input": sha((DATA / (stage + ".json")).read_bytes()),
        "stage": stage,
        "rows": [r for rows, _ in by_label for r in rows],
        "proofs": [p for _, proofs in by_label for p in proofs],
        "physical": False,
        "approved": False,
    }


def decode(data):
    stage = data["stage"]
    ideal = stage == "mapped"
    summaries = evidence.read(stage)
    proofs = {(p["label"], p["orientation"]): p for p in data["proofs"]}
    sizes = ["ideal"] if ideal else rank.SIDES
    views = ["tt"] if ideal else rank.VIEWS
    need(
        data["physical"] is data["approved"] is False
        and data["plan"] == PLAN == sha((HERE / "plan.md").read_bytes())
        and data["input"] == sha((DATA / (stage + ".json")).read_bytes())
        and len(data["proofs"]) == len(proofs) == len(LABELS) * len(sizes),
        "scope",
    )
    used = set()
    records = []
    done = set()
    for row in data["rows"]:
        k, s, c, b = row["method"], row["orientation"], row["view"], row["bit"]
        token = (k, s, c, b)
        need(
            k in LABELS
            and s in sizes
            and c in views
            and 0 <= b < 16
            and token not in done,
            "duplicated row",
        )
        done.add(token)
        p = proofs[k, s]
        info = summaries[k] if ideal else summaries[k]["sides"][s]
        metric = info["ideal"] if ideal else info["views"][c]
        j = row["test"]
        job = p["tests"][j]
        spec = job["spec"]
        used.add((k, s, j))
        need(
            p["circuit"] == info["map" if ideal else "net_sha256"]
            and 0 <= j < len(p["tests"])
            and spec["bit"] == b
            and sha(dump(spec)) == row["path"]
            and row["requirement_fs"] == 20000000 - metric["setup"][b][0]
            and row["launch"]
            == metric["setup"][b][1]
            == f"bank{'AB'[spec['launch'] // 8]}{spec['launch'] % 8}"
            and row["limiting"] == (row["requirement_fs"] == metric["period_fs"])
            and row["included_in_comparison"] == (ideal or not info["issues"])
            and row["qualified_placement"] == (not ideal and not info["issues"])
            and row["limit_violations"] == metric["limit_violations"],
            "report binding",
        )
        flat = {**row}
        for name in REASONS:
            domain, test = name.split("_")
            result = job["counts"][domain][test]
            w = result["witness"]
            n = result["count"]
            need(
                type(n) is int
                and 0 <= n <= (2**32 if domain == "programmable" else 65536)
                and (
                    (n > 0 and w and w == pairs.answer(w["u"], w["v"]))
                    or (n == 0 and w is None)
                ),
                "pair count",
            )
            if w:
                need(
                    ((w["u"] ^ w["v"]) >> spec["launch"]) & 1
                    and ((w["v"] ^ w["q2"]) >> b) & 1
                    and (domain != "feedback" or not w["mask"])
                    and (domain != "single" or w["u"] ^ w["v"] == 1 << spec["launch"]),
                    "witness domain",
                )
            flat[name] = n
        need(
            all(
                flat[q + "_direction"] >= flat[q + "_equal"]
                for q in ("feedback", "programmable", "single")
            )
            and flat["single_equal"] >= flat["single_stable"]
            and all(
                flat["programmable_" + t]
                >= max(flat[d + "_" + t] for d in ("feedback", "single"))
                for t in ("direction", "equal")
            ),
            "containment",
        )
        records.append(flat)
    need(
        len(records) == len(LABELS) * len(sizes) * len(views) * 16
        and len(used) == sum(len(p["tests"]) for p in proofs.values()),
        "path coverage",
    )
    for p in proofs.values():
        c = p["certificate"]
        n = sum(
            t["counts"][d][k]["count"] > 0
            for t in p["tests"]
            for d, k in solver.PREDICATES
        )
        need(
            c["coverage"]
            == {"example": n, "zero": len(p["tests"]) * len(solver.PREDICATES) - n}
            and c["statuses"] == solver.EXPECTED
            and c["negative"] == [1, 2]
            and c["table"]
            == "3010290cd8df22424bda8a9245f3c0b0df8a31e7e71aa70abf2b198bfb1011e0",
            "proof control",
        )
    return records


def totals(rows):
    return {
        "n": len(rows),
        **{name: sum(row[name] > 0 for row in rows) for name in REASONS},
    }


def decisions(rows, lock):
    bounds = {}
    for m in LABELS:
        eligible = [
            row for row in rows if row["method"] == m and row["included_in_comparison"]
        ]
        bounds[m] = {
            key: max(
                (r["requirement_fs"] for r in eligible if key == "all" or r[key]),
                default=None,
            )
            for key in ("all", *RULES)
        }
    tallies = {}
    for sample in ("all", "reference", "stress"):
        group = [
            row for row in lock["pairs"] if sample == "all" or row["sample"] == sample
        ]
        scores = {}
        for a, b in combinations(("all", *RULES), 2):
            counts = Counter()
            reverse = []
            for row in group:
                i, j = row["a"], row["b"]
                x, y = (rank.order(bounds[i][k], bounds[j][k]) for k in (a, b))
                cls = rank.classify(x, y)
                counts[cls] += 1
                if cls == "reversal":
                    reverse.append([i, j])
            scores[a + "_vs_" + b] = {
                "n": len(group),
                "counts": dict(counts),
                "reversals": reverse,
            }
        tallies[sample] = scores
    return {"periods_fs": bounds, "tallies": tallies}


def report(data):
    rows = decode(data)
    checks = data["proofs"]
    cases = {}
    lock = evidence.load(issue.BEFORE)
    for key in sorted({(r["orientation"], r["view"]) for r in rows}):
        chosen = [r for r in rows if (r["orientation"], r["view"]) == key]
        good = [r for r in chosen if r["included_in_comparison"]]
        limits = [r for r in good if r["limiting"]]
        cases["-".join(key)] = {
            "rows": totals(chosen),
            "included_in_comparison": totals(good),
            "qualified_placements": totals(
                [r for r in chosen if r["qualified_placement"]]
            ),
            "maxima": totals(limits),
            "ineligible": totals(
                [r for r in chosen if not r["included_in_comparison"]]
            ),
            **decisions(chosen, lock),
        }
    table = io.StringIO()
    writer = csv.DictWriter(table, fieldnames=sorted(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    summary = {
        "schema": "sv-product-coverage-summary-1",
        "physical": False,
        "approved": False,
        "plan": data["plan"],
        "stage": data["stage"],
        "records": sha(dump(data)),
        "sat": {
            k: sum(g["certificate"]["coverage"][k] for g in checks)
            for k in ("example", "zero")
        },
        "mutations": len(checks),
        "total_rows": totals(rows),
        "views": cases,
        "table": sha(table.getvalue().encode()),
    }
    return summary, table.getvalue().encode()


def save(path, data, record):
    if record and not path.exists():
        put(path, data)
    need(path.read_bytes() == data, "altered record " + path.name)


def process(stage, record=False, eda=False, fetch=False, path=None):
    data = OUTPUT / (stage + "-paths.json.gz")
    results = OUTPUT / (stage + "-totals.json")
    if record:
        need(eda or path is not None, "new run or saved acquisition needed")
        values = json.loads(path.read_bytes()) if path else make(stage, fetch)
        need(values["stage"] == stage, "phase identity")
        decode(values)
        if not data.exists():
            put(data, gzip.compress(dump(values), compresslevel=9, mtime=0))
    raw_data = gzip.decompress(data.read_bytes())
    need(
        (record and stage not in PINS) or sha(raw_data) == PINS[stage],
        "unbound stimulus results",
    )
    if eda and not record:
        need(raw_data == dump(make(stage, fetch)), "new solver results differ")
    status, buf = report(json.loads(raw_data))
    save(results, dump(status), record)
    save(OUTPUT / (stage + "-paths.csv"), buf, record)
    print("BOUND", stage, sha(raw_data), status["total_rows"], status["sat"])
    for name, view in status["views"].items():
        print(name, view["maxima"], "excluded", view["ineligible"]["n"])
    return status


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=["mapped", "placed"])
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--eda", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    process(args.stage, args.record, args.eda or args.fetch, args.fetch)
