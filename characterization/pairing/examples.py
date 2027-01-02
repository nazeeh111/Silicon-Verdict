"""Derive compact decision requests from the checked simulations."""

import argparse
from fractions import Fraction as F
from itertools import product

from .decision import margins
from .inputs import HERE, check, digest
from .menu import evaluate
from .results import BUDGET, dump, read, summarize, trial, write_new


def compile_examples():
    balanced = {f"{i:03b}": int(i.bit_count() % 2 == 0) for i in range(8)}
    out = {}
    for view in ("carry", "light", "heavy", "junctions"):
        records = read(view)
        for gap, decision in summarize(records, view).items():
            entries = out[view + "/" + gap] = {}
            for method in decision["rows"][0]["methods"]:
                for item in ("energy_aJ", "native_aJ"):
                    lanes = {"SOP": {}, "POS": {}}
                    for bits in product("01", repeat=3):
                        key = "".join(bits)
                        pair = trial(records, method, key, int(gap))
                        for name, value in zip(lanes, pair, strict=True):
                            lanes[name][key] = str(F(str(value[item])) / 1000)
                    entries[f"{view}/{method}/{item}"] = lanes
    out["pooled/180"] = {
        key: v
        for view in ("carry", "light", "heavy", "junctions")
        for key, v in out[view + "/180"].items()
    }
    out["pooled/720"] = out["carry/720"] | out["junctions/720"]
    return {
        k: {
            "schema": "sv-menu-v1",
            "scenarios": v,
            "regret_budget": str(BUDGET),
            "counter_error": 1,
            "margins": margins(balanced),
        }
        for k, v in out.items()
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save", action="store_true")
    args = p.parse_args()
    data = compile_examples()
    text = dump(data)
    path = HERE / "examples.json"
    if args.save:
        write_new(path, text)
    check(text == path.read_text(), "Examples changed")
    for k, r in data.items():
        a = evaluate(dump(r))
        print(k, a["status"], a["eligible"], a["best_guarantee"])
    print(len(data), "experiments", digest(text.encode()))
