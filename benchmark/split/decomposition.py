"""Post hoc accounting of the two distinct reasons to lose period within a budget."""

import csv
import json
from argparse import ArgumentParser
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parent / "records"
PINS = {
    "result.json": "f67cdfddf60bc2729bdedb551e9bc68b43c354288c8b1c6f599b998a277ec12a",
    "receipts.json": "d9596623b1e783c7920278d700bfa0d876a13b5b60beaeb2468023b96dd4ac25",
    "costs.csv": "92669f5a919808063ee652c82e218526bf416f4b994c0a2a250050cebd900312",
}
OUTPUT = ROOT / "decomposition.json"


def check(x, why):
    if not x:
        raise ValueError(why)


def read(file, pin):
    data = (ROOT / file).read_bytes()
    check(sha256(data).hexdigest() == pin, file)
    return data


def incurred(best, available, deployed):
    """Loss in percentage points, using exactly the same denominator throughout."""
    check(0 < best <= available <= deployed, "invalid loss ordering")
    q = Fraction(100, best)
    loss = q * (available - best)
    misrank = q * (deployed - available)
    check(loss + misrank == q * (deployed - best), "loss identity")
    return {"menu": loss, "selection": misrank, "total": loss + misrank}


def offered(options, entry):
    a, b = entry["partners"]
    x, y = options[a], options[b]
    check(x["rtl"] != y["rtl"], "duplicate source")
    ideal = [int(z["mapped_fs"]) for z in [x, y]]
    check(
        ideal == entry["mapped_fs"]
        and entry["select"] == [a, b][int(ideal[0] > ideal[1])],
        "changed ideal pick",
    )
    value = min(int(z["target"]) for z in (x, y))
    actual = int(options[entry["select"]]["target"])
    return value, actual, x["mapped"] == y["mapped"]


def classify():
    result = json.loads(read("result.json", PINS["result.json"]))
    read("receipts.json", PINS["receipts.json"])
    plans = {}
    for side in ("north", "south"):
        block = json.loads(read(side + "/partners.json", result["decisions"][side]))
        check(
            not plans.keys() & block["cases"].keys()
            and block["physical"] is block["approved"] is False,
            "changed predictions",
        )
        plans.update(block["cases"])
    menu = defaultdict(dict)
    raw = read("costs.csv", PINS["costs.csv"]).decode()
    for r in csv.DictReader(raw.splitlines()):
        item = menu[r["task"]]
        check(
            r["method"] not in item
            and int(r["target"]) == max(int(r["left"]), int(r["right"])),
            "missing or repeated side",
        )
        item[r["method"]] = r
    scores = result["scores"]
    saved = {r["task"]: r for r in scores["records"]}
    check(
        scores["complete"] == 88 == len(plans)
        and plans.keys() == saved.keys() == menu.keys(),
        "panel",
    )
    data = []
    for task, x in sorted(menu.items()):
        check(len(x) == 9, "missing label")
        offer = plans[task]
        same = x["signed"]["rtl"] == x["learned"]["rtl"]
        check(
            offer["learned"]["partners"] == ["signed", "joint" if same else "learned"],
            "different fallback",
        )
        best = min(int(r["target"]) for r in x.values())
        check(best == saved[task]["best_available_fs"], "minimum")
        cell = {"task": task, "fallback": same, "best_fs": best, "policies": {}}
        for name, choice in offer.items():
            low, actual, duplicate = offered(x, choice)
            cost = incurred(best, low, actual)
            ref = saved[task]["policies"]["pair_" + name]
            check(
                ref["choice"] == choice["select"]
                and ref["period_fs"] == actual
                and ref["regret_pct"] == float(cost["total"]),
                "wrong reported regret",
            )
            cell["policies"][name] = {
                "best_offered_fs": low,
                "actual_fs": actual,
                "same_graph": duplicate,
                **cost,
            }
        data.append(cell)
    return data


def aggregate(sample):
    check(sample, "empty stratum")
    means = {}
    for name in sorted(sample[0]["policies"]):
        rows = [x["policies"][name] for x in sample]
        means[name] = {
            **{
                k: float(mean(r[k] for r in rows))
                for k in ("menu", "selection", "total")
            },
            "same_graph": sum(r["same_graph"] for r in rows),
            "best_missing": sum(r["menu"] > 0 for r in rows),
            "chose_slower": sum(r["selection"] > 0 for r in rows),
        }
    contrasts = {}
    for a, b in (("split", "learned"), ("adaptive", "split")):
        pairs = [(r["policies"][a], r["policies"][b]) for r in sample]
        counts = Counter(
            "lower"
            if x["total"] < y["total"]
            else "higher"
            if x["total"] > y["total"]
            else "equal"
            for x, y in pairs
        )
        diff = {
            k: mean(x[k] - y[k] for x, y in pairs)
            for k in ("menu", "selection", "total")
        }
        check(diff["total"] == diff["menu"] + diff["selection"], "wrong decomposition")
        contrasts[a + "_minus_" + b] = {
            **dict(counts),
            **{k: float(v) for k, v in diff.items()},
        }
    return {"n": len(sample), "policies": means, "contrasts": contrasts}


def evaluate():
    rows = classify()
    parts = {"all": aggregate(rows)}
    for key, value in (("learned_distinct", False), ("joint_fallback", True)):
        parts[key] = aggregate([r for r in rows if r["fallback"] == value])
    return {
        "evidence": "post_hoc_asic_estimates",
        "physical": False,
        "approved": False,
        "sources": PINS,
        "groups": parts,
        "rows": rows,
    }


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    result = evaluate()
    encoded = (
        json.dumps(result, default=str, indent=2, sort_keys=True) + "\n"
    ).encode()
    if cli.parse_args().record:
        with OUTPUT.open("xb") as f:
            f.write(encoded)
    check(encoded == OUTPUT.read_bytes(), "different loss allocation")
    for name, group in result["groups"].items():
        print(name, group["n"], group["contrasts"])
        for k in ("split", "learned", "adaptive"):
            print(k, group["policies"][k])
