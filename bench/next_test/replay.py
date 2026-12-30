"""Blind the planner to response vectors and charge interval or actual errors separately."""

import argparse
import csv
import hashlib
import io
import json
import zlib
from collections import Counter
from fractions import Fraction as Q
from functools import cache
from pathlib import Path

import check
from unfamiliar import run_batch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FILES = {
    "bench/fourpair/estimates/probes.csv": "29dc84d40059d006cffd6311159796997beb3a628bfc15f0bed8c271c6906e7a",
    "external/shortlist/records/menus.csv": "8e9bb81e3707e6dde64a10123af03bcbd641856df1c09d65a278df8c65cf2f0f",
    "external/shortlist/records/test.csv": "c413ab48583c07f3469a00a5ab39aa816c54fb426b30d7a6ed1c7db020b58fb3",
    "bench/next_test/plan.md": "a0b6faa8af5ab407547dc286e1459c9ef35ff238f0623763f674ed47df24c76b",
}
RATIO = Q(101, 100)
TARGET = Q(10201, 10000)
M = 10**6
ROWS = ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))
METHODS = ("adaptive", "bracket", "champion", "fixed")
need = check.need


def sha(data):
    return hashlib.sha256(data).hexdigest()


def content(path):
    raw = (ROOT / path).read_bytes()
    need(sha(raw) == FILES[path], "source bytes")
    return raw


def read(path):
    return list(csv.DictReader(io.StringIO(content(path).decode("ascii"))))


def corpus():
    labels = ("direct", "signed", "binary", "skew")
    queries = read("bench/fourpair/estimates/probes.csv")
    need(
        len(queries) == 2457
        and len({(r["case"], r["corner"]) for r in queries}) == 2457,
        "query set",
    )
    for q in queries:
        for placement in ("four", "exchange4"):
            prices = [Q(q[f"{placement}_{option}_fs"]) for option in labels]
            tag = "static" if q["case"] == "static" else "conditional"
            yield tag, q["case"], placement, q["corner"], prices
    observations = read("external/shortlist/records/test.csv")
    values = {}
    for r in observations:
        key = (r["dut"], r["vdd"], r["vbbn"], r["vbbp"])
        need(r["status"] == "ok" and key not in values, "unusable held setting")
        f, i = Q(r["frequency"]), Q(r["vdd_current"])
        need(f > 0 and i != 0, "invalid setting")
        values[key] = abs(i) / (f * f)
    used = set()
    for row in read("external/shortlist/records/menus.csv"):
        for u in range(6, 11):
            keys = [
                (str(u), row["supply"], row[f"x{k}"], row[f"y{k}"]) for k in range(4)
            ]
            need(not used.intersection(keys), "duplicate use")
            used.update(keys)
            yield (
                row["panel"],
                row["id"],
                str(u),
                row["supply"],
                [values[t] for t in keys],
            )
    need(set(values) == used and len(used) == 2720, "allocation")


def canonical_menu(text):
    p = check.decode(text)
    need(
        p["names"] == ["Direct", "Signed", "Binary", "Skew"]
        and p["rows"] == [[a, b, 10000, 1, "."] for a, b in ROWS],
        "menu identity or ordering",
    )
    return text


@cache
def evidence(history):
    options = check.decode(canonical_menu((HERE / "menu.csv").read_text()))
    return check.tight(options, history)


def winner(i, answer):
    return ROWS[i][0 if answer == "L" else 1]


def duel(i, j):
    return ROWS.index(tuple(sorted((i, j))))


def request(history, method, tree):
    if method == "adaptive":
        return tree[history].get("test")
    size = 6 - history.count(".")
    if method == "fixed":
        return size if size < 6 else None
    if size == 0:
        return 0
    if size == 3:
        return None
    first = winner(0, history[0])
    if method == "bracket":
        if size == 1:
            return 5
        return duel(first, winner(5, history[5]))
    if size == 1:
        return duel(first, 2)
    k = duel(first, 2)
    return duel(winner(k, history[k]), 3)


def decide(h, strategy, tree):
    risk = evidence(h)
    if strategy == "adaptive":
        return tree[h]["choose"]
    if strategy == "fixed":
        return min(range(4), key=lambda j: (risk[j] is None, risk[j] or 0, j))
    first = winner(0, h[0])
    if strategy == "bracket":
        last = duel(first, winner(5, h[5]))
    else:
        k = duel(first, 2)
        last = duel(winner(k, h[k]), 3)
    return winner(last, h[last])


def all_paths(price, method, tree):
    best = min(price)

    def visit(h, exact, adverse):
        i = request(h, method, tree)
        if i is None:
            chosen = decide(h, method, tree)
            q = evidence(h)[chosen]
            ratio = price[chosen] / best
            need(q is None or ratio <= q, "violated implied bound")
            yield (ratio, h, chosen, exact, adverse, q is not None and q <= TARGET)
            return
        need(h[i] == ".", "repeated comparison")
        a, b = ROWS[i]
        left, right = price[a], price[b]
        correct = "L" if left <= right else "R"
        flip = max(left, right) <= RATIO * min(left, right) and left != right
        worst = ("R" if correct == "L" else "L") if flip else correct
        for label in "LR":
            if (left if label == "L" else right) > RATIO * (
                right if label == "L" else left
            ):
                continue
            yield from visit(
                h[:i] + label + h[i + 1 :],
                exact and label == correct,
                adverse and label == worst,
            )

    yield from visit("......", True, True)


def summarize(rows):
    # Round for storage at 0.001 ppm per vector. Never decide a pass with this rounded value.
    v = [r[0] for r in rows]
    return {
        "decisions": len(rows),
        "higher_than_minimum": sum(r[1] for r in rows),
        "exceeded_limit": sum(r[2] for r in rows),
        "not_certified": sum(r[3] for r in rows),
        "sum_ppb": sum(v),
        "max_ppb": max(v),
        "mean_ppb": str(Q(sum(v), len(v))),
        "tests": sum(r[4] for r in rows),
    }


def play():
    # These two solver queries contain no vector from the corpus.
    content("bench/next_test/plan.md")
    menu = canonical_menu((HERE / "menu.csv").read_text())
    statements = [{"csv": menu, "limit": k} for k in (20100, 20099)]
    received = run_batch(statements)
    for query, result in zip(statements, received, strict=True):
        check.check(check.decode(query["csv"], query["limit"]), result)
    answer, blocked = received
    need(
        answer["cost"] == 3
        and answer["fixed"]["cost"] == 6
        and blocked["status"] == "impossible",
        "design",
    )
    policy = answer["tree"]
    body = io.StringIO(newline="")
    writer = csv.writer(body, lineterminator="\n")
    writer.writerow(
        [
            "panel",
            "id",
            "context",
            "condition",
            "method",
            "mode",
            "history",
            "chosen",
            "excess_ppb",
            "nonminimal",
            "above_limit",
            "uncertified",
            "tests",
            "legal_paths",
        ]
    )
    summary = {}
    count = Counter()
    for tag, label, ctx, scenario, prices in corpus():
        need(len(prices) == 4 and min(prices) > 0, "cost domain")
        count[tag] += 1
        for method in METHODS:
            choices = list(all_paths(prices, method, policy))
            (perfect,) = [x for x in choices if x[3]]
            (adverse,) = [x for x in choices if x[4]]
            biggest = max(choices, key=lambda x: (x[0], not x[5], x[1]))
            for mode, (ratio, h, w, *_, cert) in (
                ("exact", perfect),
                ("adverse", adverse),
                ("worst", biggest),
            ):
                if mode == "worst":
                    # At least one reachable leaf fails to certify the target.
                    cert = all(x[5] for x in choices)
                values = (
                    round((ratio - 1) * 10**9),
                    int(ratio > 1),
                    int(ratio > TARGET),
                    int(not cert),
                    6 - h.count("."),
                )
                if method in ("adaptive", "bracket", "fixed"):
                    need(cert and ratio <= TARGET, "unexpected failure")
                writer.writerow(
                    [
                        tag,
                        label,
                        ctx,
                        scenario,
                        method,
                        mode,
                        h,
                        w,
                        *values,
                        len(choices),
                    ]
                )
                summary.setdefault((tag, method, mode), []).append(values)
    need(
        count
        == {"conditional": 4908, "static": 6, "reference": 340, "disagreement": 340},
        "panel census",
    )
    stats = {
        k: {
            m: {r: summarize(summary[k, m, r]) for r in ("exact", "adverse", "worst")}
            for m in METHODS
        }
        for k in count
    }
    csv_raw = body.getvalue().encode("ascii")
    register = {
        "plan": "66d0ea2544d1e9b4c05b234e9945f34477bd8269",
        "source": FILES,
        "inputs": dict(count),
        "limit_ppm": 20100,
        "next_lower_limit_ppm": 20099,
        "adaptive": answer["cost"],
        "fixed": answer["fixed"]["cost"],
        "lower_limit": blocked["status"],
        "coverage": "finite retrospective replay, simulated binary replies only",
        "external_credit": "Tim Strobel (2026), DaRUS V1 doi:10.18419/DARUS-5866, CC BY 4.0. Derived comparisons.",
        "project_measurements": 0,
        "hardware_authorized": False,
        "cases_sha256": sha(csv_raw),
        "panels": stats,
    }
    return csv_raw, (json.dumps(register, sort_keys=True, indent=2) + "\n").encode()


def run(record):
    raw, report = play()
    log = HERE / "decisions.csv.z"
    meta = HERE / "replay.json"
    if record:
        need(not (log.exists() or meta.exists()), "existing evidence")
        with log.open("xb") as f:
            f.write(zlib.compress(raw, 9))
        with meta.open("xb") as f:
            f.write(report)
    z = zlib.decompressobj()
    recovered = z.decompress(log.read_bytes(), 8 * 1024**2)
    need(
        z.eof
        and not z.unused_data
        and recovered == raw
        and meta.read_bytes() == report,
        "replay differs",
    )
    print("Replayed", len(raw.splitlines()) - 1, "policy outcomes.", sha(raw))
    for k, tab in json.loads(report)["panels"].items():
        print(
            k,
            [
                (
                    m,
                    v["worst"]["max_ppb"],
                    v["worst"]["not_certified"],
                    v["worst"]["exceeded_limit"],
                )
                for m, v in tab.items()
            ],
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    run(args.record)
