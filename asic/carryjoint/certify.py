"""Verify signed input costs using only the standard library and the independent reader."""

import argparse
import gzip
import importlib.util
import json
from hashlib import sha256
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / "records"
JOINT = ("carryjoint", "carryflipjoint")
LOCKS = {
    "64": "079c0e8c6591654e227f0dc6db49c74eab7c878602a9668fef74416e0c9664d3",
}
PROTOCOL = "a226129a6f96a8ff8284c1735b5b727999d4e208c6b0e7bb8214cdd6b841724b"


def load_verifier():
    # Stay independent of the generator, EDA tools and third-party dependencies.
    spec = importlib.util.spec_from_file_location(
        "independent", HERE.parent / "carryspan/verify_mixed.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


reader = load_verifier()
require = reader.require


def original_bounds(sets):
    """Direct scalar enumeration, independent of the generator's bit masks."""
    masks = [[i for i, row in enumerate(sets) if k in row] for k in set.union(*sets)]
    envelope = {}
    for prices in product(range(3), repeat=len(sets)):
        slope = sum(prices)
        total = sum(min(2, sum(prices[k] for k in hits)) for hits in masks)
        envelope[slope] = max(total, envelope.get(slope, 0))
    return [
        max((cost - p * price + 1) // 2 for price, cost in envelope.items())
        for p in range(max(map(len, sets)) + 1)
    ]


def compare(analysis, columns, old):
    limits = original_bounds(columns)
    require(
        len(limits) == old["budgets"] == len(analysis["frontier"])
        and [sorted(r) for r in columns] == old["lanes"],
        "original population",
    )
    missed = []
    for p, (b, entry) in enumerate(zip(limits, analysis["frontier"], strict=True)):
        unit = entry.get("unit", 2)
        value = entry["broadcast"]
        require(value >= b and (unit == 3) == (value > b), "wrong extension scope")
        if unit == 3:
            missed.append((p, b))
    require(
        missed == [(r["private"], r["broadcast_bound"]) for r in old["uncertified"]],
        "changed failures",
    )
    return len(missed)


def verify(density):
    root = ROOT / density
    payload = reader.fixed(root / "trial-book.json", LOCKS[density])
    book = json.loads(payload)
    original = json.loads(reader.fixed(root / "original.json", book["original"]))
    reader.fixed(HERE / "capacity.md", PROTOCOL)
    expected = {name + ("60" if density == "60" else "") for name in JOINT}
    require(
        book["plan"] == PROTOCOL
        and int(density) == book["density_percent"] == original["density_percent"]
        and book["method"] == original["method"] == reader.POLICY
        and book["physical"]
        is book["approved"]
        is original["physical"]
        is original["approved"]
        is False
        and set(original["layouts"]) == set(book["layouts"]) == expected,
        "layout group",
    )
    score = {
        "mixed": 0,
        "pure": 0,
        "transactions": 0,
        "certificates": 0,
        "three_credit": 0,
    }
    for mode, item in book["layouts"].items():
        doc = json.loads((ROOT / (mode + ".json")).read_bytes())
        old = original["layouts"][mode]
        require(
            item["group"] == "joint"
            and item["electrical_exclusion"]
            is doc["electrical_exception"]
            is old["electrical_exclusion"]
            and item["timing"] == old["timing"]
            and set(item["analysis"]) == set(item["signs"]) == {"rise", "fall"},
            "assignment or condition",
        )
        paths = {}
        for c, h in old["timing"].items():
            buf = gzip.decompress(
                (root / "timing" / (mode + "-" + c + ".rpt.gz")).read_bytes()
            )
            require(sha256(buf).hexdigest() == h, "different timing endpoint")
            paths[c] = json.loads(buf)
        clocks, commands, bounds = reader.verify_sample(
            (mode, item), {**old, "group": "joint"}, paths, extended=True
        )
        score["mixed"] += clocks
        score["transactions"] += commands
        score["certificates"] += bounds
        gaps = 0
        for sign, entry in item["analysis"].items():
            sets = reader.classes(paths, sign, 8)
            score["pure"] += entry["pure_cost"]
            gaps += compare(entry, sets, old["signs"][sign])
        require((old["status"] == "incomplete") == bool(gaps), "missing failure")
        score["three_credit"] += gaps
    require(
        score == book["cost"] and original["complete"] is (score["three_credit"] == 0),
        "aggregate accounting",
    )
    print("Verified", density, "percent", score)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("density", choices=LOCKS)
    verify(cli.parse_args().density)
