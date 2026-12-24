"""Recompute the three-live-signal diagnostic without the upstream packages."""

import json
from collections import Counter
from hashlib import sha256
from itertools import product

from asic.recurrence import archives

from . import diagnose, issue, optimum
from .program import MODES, RELEASE, canonical, need

STAGE = "process-sparse-diagnose"
ROOT = issue.ROOT / "row-tests"
ORIGIN = "eae41d588f45cafcfb6678686766e6d306dcd20a"
PIN = {
    "commit": "1d825c4158e1e557ecf18c05d2ec32fb492b840e",
    "manifest_sha256": "624fa707f504d762f1e4c6d09372de4fdd7dc2638a9538a3ac49d1a0041f4148",
    "run": "51631643135",
}
NAMES = ("environment.json", "row-trials.json")


def validate(items, receipt):
    meta = archives.check(receipt, STAGE)
    need(receipt["pin"] == PIN and meta["head_sha"] == ORIGIN, "diagnostic run")
    need(
        {
            issue.PREFIX + key: sha256(canonical(value)).hexdigest()
            for key, value in items.items()
        }
        == meta["files"],
        "diagnostic file set",
    )
    env = items["environment.json"]
    need(
        env["source"] == RELEASE["source"] and env["threads"] == 1,
        "weights or thread count",
    )
    return diagnose.replay(items["row-trials.json"])


def read(raw=False, fetch=False):
    need(not fetch or raw, "pass --raw with --fetch")
    items, receipt = archives.read(STAGE, NAMES, prefix=issue.PREFIX, root=ROOT)
    data = validate(items, receipt)
    if raw:
        archives.raw(receipt, STAGE, fetch)
    return data


def admit():
    receipt, files = archives.seal(PIN["run"], PIN["commit"], STAGE)
    items = {name: json.loads(files[issue.PREFIX + name]) for name in NAMES}
    validate(items, receipt)
    archives.retain(receipt, STAGE, files, NAMES, prefix=issue.PREFIX, root=ROOT)


def results(data):
    out = {}
    for (form, k, beam, name), row in data.items():
        solutions = [z[0] for z in row["programs"] if z]
        prices = Counter(x["charge"] for x in solutions)
        need(all(x >= optimum.minimum(0) for x in prices), "contradicts lower bound")
        label = f"{form}-{k}-{beam}"
        out.setdefault(label, {})[name] = {
            "prices": dict(prices),
            "solved": len(solutions),
            "optimal": prices[64],
            "calls": sum(row["calls"]),
        }
    return out


def compare():
    result = {}
    for run in ("first", "replay"):
        _, chosen = issue.read(run)
        result[run] = {}
        for method in MODES:
            vector = [chosen[p, m, method] for p, m in product(range(4), range(8))]
            result[run][method] = [
                sum(z is not None for z in vector),
                sum(
                    1
                    for j, z in enumerate(vector)
                    if z and z["charge"] == optimum.minimum(j // 8)
                ),
            ]
    return result


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--admit", help=argparse.SUPPRESS, action="store_true")
    args = cli.parse_args()
    if args.admit:
        admit()
    d = read(args.raw, args.fetch)
    print("Primary [solved, optimal]", compare())
    print("Intervention, then solved/optimal/states for", *MODES)
    for label, group in results(d).items():
        print(
            label,
            *[
                "/".join(str(v[k]) for k in ("solved", "optimal", "calls"))
                for v in group.values()
            ],
        )
    print(
        "Trials",
        len(d) * 8,
        "solutions",
        sum(len(c) for g in d.values() for c in g["programs"]),
    )
