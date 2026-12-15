"""Read the fixed commands, delays and trial CSV with only the Python standard library."""

import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / "records"
STUDY = "b5b5379acf93f09c0513d0e947086268c8cf7e0d6ca17f2c83ac3c4657692714"
RECEIPT = "daf952c271f2135e456be2b6b27a1db3264a22f8a6e28bf5269a9fe273382adb"
OUTPUT = ROOT / "recount.json"
RULES = ("midpoint", "corrected", "interval")


def check(ok, why):
    if not ok:
        raise ValueError(why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def scalar(data):
    return (json.dumps(data, separators=(",", ":")) + "\n").encode()


def retrieve():
    register = gzip.decompress((HERE / "sealed.json.gz").read_bytes())
    pin = (ROOT / "feedback-orders.json").read_bytes()
    data = (ROOT / "answers.json").read_bytes()
    check(
        sha(register) == STUDY
        and sha(pin) == RECEIPT
        and sha(data)
        == json.loads(pin)["manifest"]["files"]["audit/orders/reports/answers.json"],
        "wrong study",
    )
    book = json.loads(register)
    answers = json.loads(data)
    check(
        answers["physical"] is answers["approved"] is False
        and answers["registration"] == STUDY,
        "source",
    )
    with (ROOT / "orders.csv").open(newline="") as s:
        reader = iter(csv.DictReader(s))
        inventory = set()
        outcomes = []
        for case in book["cases"]:
            delays = []
            script = []
            headroom = []
            for place in ("mixed", "swapped"):
                entries = [book["paths"][place][name] for name in case["paths"][place]]
                for corner in ("ff", "tt", "ss"):
                    t = []
                    for entry in entries:
                        job = entry["scripts"][corner]
                        item = answers["results"][place][job]
                        check(
                            item["status"] == "exact"
                            and type(item["fs"]) is int
                            and item["fs"] > 0,
                            "missing reply",
                        )
                        script.append([place, job])
                        inventory.add((place, job))
                        t.append(item["fs"])
                    delays.extend([t[::2], t[1::2]])
                    headroom.append(
                        min(t) - book["summary"]["inputs"][place]["controls"][corner]
                    )
            for rule in RULES:
                row = next(reader)
                outcome = decode(
                    row, case, delays, rule, min(headroom), sha(scalar(script))
                )
                outcomes.append(outcome)
        check(
            next(reader, None) is None
            and len(outcomes) == 864
            and len(inventory) == 6036,
            "wrong rows or identity count",
        )
        return outcomes


def decode(row, case, times, rule, room, signature):
    check(len(times) == 12 and all(len(r) == 2 for r in times), "timing comparisons")
    costs = [sum(t[i] - min(t) for t in times) for i in range(2)]
    gaps = [min(t[1 - i] - t[i] for t in times) for i in range(2)]
    actual = next((str(k) for k in range(2) if gaps[k] > 0), "")
    f = case["forecast"][rule]
    s = [min(x, f["headroom"]) for x in f["leads"]]
    old, new, end = (
        int(s[0] < s[1]),
        int(f["leads"][0] < f["leads"][1]),
        int(s[0] <= s[1]),
    )
    expect = {
        "id": case["id"],
        "group": case["group"],
        "script_set": signature,
        "forecast": rule,
        "original": str(old),
        "lead": str(new),
        "reversed_labels": str(end),
        "status": "uniform" if actual else "mixed",
        "actual": actual,
        "score_fs": str(max(s)),
        "tie": str(s[0] == s[1]),
        "headroom_fs": str(room),
    }
    for key, i in (("original", old), ("lead", new)):
        expect[key + "_opposite"] = str(bool(actual and str(i) != actual))
        expect[key + "_loss_sum_fs"] = str(costs[i])
        expect[key + "_passes"] = str(gaps[i] > 50000 and room > 50000)
    check(row == expect, "bad CSV entry " + case["id"] + " " + rule)
    return dict(
        row,
        family=case["family"],
        change_fs=costs[new] - costs[old],
        orientation_changed=old != new,
        margin_loss_fs=costs[1 - old] - costs[old],
        last_cost_fs=costs[end],
        last_wrong=int(bool(actual and str(end) != actual)),
    )


def stats(rows):
    n = len(rows)
    counts = Counter(row["status"] for row in rows)
    shifts = [r["change_fs"] for r in rows]
    return {
        "cases": n,
        "uniform": counts["uniform"],
        "mixed": counts["mixed"],
        "changed": sum(r["orientation_changed"] for r in rows),
        "lower_same_higher": [
            sum(x < 0 for x in shifts),
            shifts.count(0),
            sum(x > 0 for x in shifts),
        ],
        "delta_sum_fs": sum(shifts),
        "delta_mean_ps": sum(shifts) / (n * 12000) if n else None,
        "actual_tied": [
            sum(r["tie"] == "True" and r["actual"] == v for r in rows)
            for v in ("0", "1", "")
        ],
        "largest_local_mean_increase_ps": max(shifts) / 12000 if n else None,
        "largest_local_mean_decrease_ps": -min(shifts) / 12000 if n else None,
        "excess_fs": [
            sum(int(r[col]) for r in rows)
            for col in ("original_loss_sum_fs", "lead_loss_sum_fs", "last_cost_fs")
        ],
        "opposite": [
            sum(r[q + "_opposite"] == "True" for r in rows)
            for q in ("original", "lead")
        ]
        + [sum(r["last_wrong"] for r in rows)],
    }


def reproduce():
    values = retrieve()
    scores = json.loads((ROOT / "result.json").read_bytes())
    check(scores["table"] == sha((ROOT / "orders.csv").read_bytes()), "different CSV")
    summary = {}
    for group in ("random", "stress"):
        for family in ("product", "filter", "pooled"):
            for rule in RULES:
                pool = [
                    r
                    for r in values
                    if r["group"] == group
                    and r["forecast"] == rule
                    and family in ("pooled", r["family"])
                ]
                unique = {}
                for row in pool:
                    unique.setdefault(row["script_set"], row)
                for key, rows in [("all", pool), ("distinct", list(unique.values()))]:
                    observed = stats(rows)
                    expected = scores["groups"][group][family][key][rule]
                    check(
                        [observed[k] for k in ("cases", "uniform", "mixed", "changed")]
                        == [expected[k] for k in ("n", "uniform", "mixed", "changed")],
                        "count",
                    )
                    for i, k in enumerate(("winner", "lead", "last")):
                        check(
                            observed["excess_fs"][i] == expected[k]["excess_sum_fs"]
                            and observed["opposite"][i] == expected[k]["opposite"],
                            "cost",
                        )
                    summary[f"{group}-{family}-{rule}-{key}"] = observed
    return {
        "registration": STUDY,
        "evidence": "conditional_static_timing",
        "physical": False,
        "approved": False,
        "results": summary,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    data = reproduce()
    body = (json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    if args.record:
        with OUTPUT.open("xb") as f:
            f.write(body)
    check(body == OUTPUT.read_bytes(), "recount changed")
    print("VERIFIED", data["results"]["random-pooled-midpoint-all"])
