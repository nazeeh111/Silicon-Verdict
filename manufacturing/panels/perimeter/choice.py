"""Compare printed passive loads under every integer cap on signal importance."""

import argparse
import csv
import gzip
import json
from collections import Counter
from fractions import Fraction as Q
from hashlib import sha256
from io import StringIO
from pathlib import Path

from manufacturing.loading import contrast, rational

ROOT = Path(__file__).resolve().parent / "records"
LEDGER = ROOT / "loads"
OLD = contrast.STORE / "edge-four"
PIN = "8f31f1e36190a4ddbff9a195693d0804fafca3147f2db89cdba91fa2bbacf054"
RECORDS = {
    "summary.json": "01c9d830b56f0f743a9422c7df6b3cb606a6be4a009f1ee25ca5e29df35f117b",
    "signals.csv": "85f6f01cf4f06782162368d3dec70017238265daeeb271c40866898c38036d43",
    "exact.csv": "1c83670d1fd78474a49751987897ecdf28c0a17b0fff6e35c352ce57fd50196f",
}
check = contrast.check


def nonnegative(x):
    return max(x, Q(0))


def frontier(delta):
    """A feasible capped distribution is uniform on each chosen k-set."""
    check(
        bool(delta) and all(type(v) is Q for v in delta.values()),
        "expected rational loads",
    )
    order = sorted(delta, key=lambda n: (delta[n], n))
    best = worst = Q(0)
    for index, (low, high) in enumerate(zip(order, reversed(order), strict=True), 1):
        best += delta[low]
        worst += delta[high]
        old = nonnegative(-best / index)
        new = nonnegative(worst / index)
        yield index, old, new, ("210" if old < new else "285" if new < old else "tie")


def group(diff):
    result = []
    rows = list(frontier(diff))
    for k, old, new, decision in rows:
        if not result or result[-1][-1] != decision:
            result.append([k, k, decision])
        else:
            result[-1][1] = k
    floor, ceiling = min(diff.values()), max(diff.values())
    return {
        "count": len(rows),
        "directions": dict(Counter(rational.sign(v) for v in diff.values())),
        "ranges": result,
        "mean_285_minus_210": str(sum(diff.values()) / len(diff)),
        "low": str(min(diff.values())),
        "high": str(max(diff.values())),
        "least_nets": sorted(k for k, v in diff.items() if v == floor),
        "greatest_nets": sorted(k for k, v in diff.items() if v == ceiling),
        "at_one": {"210": str(rows[0][1]), "285": str(rows[0][2])},
        "single_omission": dict(Counter(omission(diff))),
    }


def omission(diff):
    if len(diff) < 2:
        return
    vals = sorted(diff.values())
    for v in diff.values():
        low = vals[1] if v == vals[0] else vals[0]
        high = vals[-2] if v == vals[-1] else vals[-1]
        old, new = nonnegative(-low), nonnegative(high)
        yield "210" if old < new else "285" if new < old else "tie"


def new_data():
    raw = gzip.decompress((LEDGER / "network.json.gz").read_bytes())
    check(sha256(raw).hexdigest() == PIN, "unverified network")
    network = json.loads(raw)
    files = {p: (LEDGER / p).read_bytes() for p in RECORDS}
    check(
        all(sha256(v).hexdigest() == RECORDS[p] for p, v in files.items()),
        "changed loads",
    )
    meta = json.loads(files["summary.json"])
    check(
        meta["layout"] == network["layout"] == "perimeter"
        and meta["units"] == "1e-24 F"
        and meta["physical"] is meta["approved"] is False
        and meta["gds"] == network["networks"]["filler"]["gds"],
        "incorrect comparison",
    )
    old = json.loads(gzip.decompress((OLD / "network.json.gz").read_bytes()))
    check(
        all(
            network[k] == old[k]
            for k in ("pnl", "placed", "paths", "ports", "extracted")
        )
        and network["networks"]["bare"] == old["networks"]["bare"],
        "unmatched topology",
    )
    # Reuse the exact reduction of the first bare model only after proving its identity.
    bare, earlier, groups = contrast.read("edge-four")
    after = rational.reduce_network(network["networks"]["filler"]["model"])
    check(
        set(after) == set(bare) and len(after) == meta["signals"] == 366, "net census"
    )
    changes = {}
    rows = csv.DictReader(StringIO(files["exact.csv"].decode()))
    intervals = csv.DictReader(StringIO(files["signals.csv"].decode()))
    for name, row, w in zip(sorted(after), rows, intervals, strict=True):
        value = after[name] - bare[name]
        check(
            row["signal"] == name == w["signal"]
            and w["spice_node"] == network["extracted"]["nets"][name]
            and all(
                int(row[g]) == int(w[g]) == int(name in s) for g, s in groups.items()
            )
            and Q(row["bare"]) == bare[name]
            and Q(row["filler"]) == after[name]
            and Q(row["change"]) == value
            and row["sign"] == rational.sign(value)
            and int(w["filler_lo"]) <= after[name] <= int(w["filler_hi"])
            and int(w["filler_change_lo"]) <= value <= int(w["filler_change_hi"]),
            "net mismatch " + name,
        )
        changes[name] = value
    for k, members in groups.items():
        item = meta["groups"][k]
        check(
            len(members) == item["count"]
            and Counter(rational.sign(changes[n]) for n in members) == item["exact"]
            and max(abs(changes[n]) for n in members) == Q(item["maximum"]),
            "load comparison",
        )
    return bare, earlier, changes, groups


def assess():
    bare, old, new, groups = new_data()
    summary = contrast.compare((bare, old, groups), (bare, new, groups))
    groups = {**groups, "all": set(bare)}
    data = {}
    out = StringIO()
    table = csv.writer(out, lineterminator="\n")
    table.writerow(["group", "k", "worst_210_F", "worst_285_F", "minimax_nm"])
    for k, nets in groups.items():
        delta = {n: new[n] - old[n] for n in nets}
        data[k] = group(delta)
        if k != "all":
            check(
                summary[k]["difference"] == data[k]["directions"], "inconsistent sign"
            )
        for count, first, second, choice in frontier(delta):
            table.writerow(
                [
                    k,
                    count,
                    format(float(first) / 1e24, ".12g"),
                    format(float(second) / 1e24, ".12g"),
                    choice,
                ]
            )
        print(
            "EXPOSURE",
            k,
            data[k]["directions"],
            data[k]["ranges"],
            data[k]["single_omission"],
            flush=True,
        )
    body = out.getvalue().encode("ascii")
    result = {
        "schema": "sv-fill-regret-1",
        "physical": False,
        "approved": False,
        "integrated": False,
        "evidence": "printed_passive_capacitors",
        "units": "1e-24 F",
        "identity_210": contrast.PINS["edge-four"],
        "identity_285": PIN,
        "relative_to_bare": summary,
        "groups": data,
        "frontier_csv": sha256(body).hexdigest(),
    }
    return {
        "choice.json": (json.dumps(result, indent=2, sort_keys=True) + "\n").encode(
            "ascii"
        ),
        "frontier.csv": body,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    opts = cli.parse_args()
    files = assess()
    for name, body in files.items():
        path = LEDGER / name
        if opts.record:
            with path.open("xb") as f:
                f.write(body)
        check(path.read_bytes() == body, "changed load frontier")
        print(name, sha256(body).hexdigest())


if __name__ == "__main__":
    main()
