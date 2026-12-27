"""Portable recount of the deposited E observations. No network or device access."""

import json
from collections import Counter
from itertools import chain
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import count, edges
from . import protocol as wire

BASE = Path(__file__).resolve().parent / "edges"
SEALS = {
    "order": "5290165451151dafa189ea4fafc5bf1af561cc9ce7075ef47ff45ed0003903ee",
    "hold": "51efb29465b68c5228910c7876df7bf46544f1fc4d03e3fe2f7f4ced9246655f",
    "limits": "ce9583976e156a8a0c9d722063b26ddd54f5bc0ee416208d8eb3476198843ca0",
}


def deposited(key):
    data = count.decode(BASE / (key + ".json.z"))
    require(
        digest(formatted(data)) == SEALS[key]
        and data["unit_fs"] == 500
        and data["physical"] is False,
        "unbound timing result",
    )
    return data


def summarize(launch, order, hold, limits):
    require(limits["hold_sha256"] == digest(formatted(hold)), "wrong sampling check")
    observed = launch["rows"]
    by_key = {
        (r["mode"], r["branch"], r["carry"], r["corner"], r["lane"]): r
        for r in observed
    }
    require(len(by_key) == len(observed) == 144, "observation identity")
    totals = Counter()
    timing = []
    for mode in wire.LAYOUTS:
        a = order["layouts"][mode]
        b = hold["layouts"][mode]
        require(
            b["trials"] == 36
            and b["registers"] == 142
            and b["switching"] == [288, 289, 330, 331],
            "state coverage",
        )
        for corner in ("ff", "tt", "ss"):
            t = a["timing"][corner]
            gate = b[corner]
            early, late = t["earliest"], t["latest"]
            gap = early - late - order["reserve"]
            require(
                early == min(sum(v for _, v in c) for c in t["early_chains"])
                and len(t["all_D"]) == 64
                and late == max(t["all_D"]) == sum(v for _, v in t["late_chain"])
                and gap == t["separation"]
                and t["ordered"] is (gap > 0),
                "arrival witness",
            )
            limit = limits["layouts"][mode][corner]
            full = limit["critical"]
            rows = gate["rows"]
            registers = {i for i, _, _ in rows}
            require(
                len(registers) == len(rows) == 142
                and limit["blocked_at_limit"]
                and sorted(chain.from_iterable(limit["stages_below_limit"]))
                == sorted(registers),
                "hold inventory",
            )
            for item in gate["screens"]:
                h = item["inductive"]
                budget = item["reserve"]
                require(
                    item["all_register_margin"] == min(v for _, _, v in rows) - budget
                    and item["conventional"] == sum(v > budget for _, _, v in rows)
                    and h["safe"] == 142 - len(h["unresolved"])
                    and (h["safe"] == 142) == (budget < full)
                    and sorted(chain(*h["rounds"], h["unresolved"]))
                    == sorted(registers),
                    "inconsistent hold records",
                )
            test = gate["screens"][1]
            require(test["reserve"] == 500, "relative reserve")
            safe = test["inductive"]["safe"]
            timing.append(
                {
                    "layout": mode,
                    "corner": corner,
                    "gap_fs": gap * 500,
                    "conventional_minimum_fs": test["all_register_margin"] * 500,
                    "proved_at_250ps": safe,
                    "unresolved_registers": test["inductive"]["unresolved"],
                    "strict_limit_fs": full * 500,
                }
            )
            totals["ordered_corners"] += gap > 0
            totals["sampling_complete"] += safe == 142
            totals["conventional_registers"] += test["conventional"]
            totals["unresolved_registers"] += 142 - safe
            totals["register_pairs"] += limit["paths"]
        for left, right in zip(a["lanes"][::2], a["lanes"][1::2], strict=True):
            require(
                left["lane"] == 0
                and right["lane"] == 1
                and all(left[k] == right[k] for k in ("branch", "corner", "carry")),
                "bad lane pair",
            )
            branch = left["branch"]
            qualified = all(r["time_ordered"] for r in (left, right))
            same = all(r["matches_target"] for r in (left, right))
            for r in (left, right):
                o = by_key.pop((mode, branch, r["carry"], r["corner"], r["lane"]))
                require(
                    r["paired_strict"] == o["paired"]["strict"]
                    and r["matches_target"] == o["target_match"]
                    and r["time_ordered"]
                    == (
                        a["timing"][r["corner"]]["ordered"]
                        and not (
                            r["held_difference"]
                            or r["wrong_transitions"]
                            or r["unresolved_sides"]
                        )
                    ),
                    "transition classification",
                )
            totals[branch + "_pairs"] += 1
            totals[branch + "_ordered"] += qualified
            totals[branch + "_ordered_target"] += qualified and same
            if b[left["corner"]]["screens"][1]["inductive"]["safe"] == 142:
                totals[branch + "_with_sampling_check"] += qualified and same
    require(not by_key, "missed observed lane")
    return {
        "evidence": "simulations_and_printed_delay_bounds",
        "hardware_authenticated": False,
        "timing_signoff": False,
        "approved": False,
        "asic_banks": launch["asic_banks"],
        "fpga_sessions": launch["fpga_sessions"],
        "totals": dict(sorted(totals.items())),
        "minimum_separation_fs": min(t["gap_fs"] for t in timing),
        "minimum_conventional_fs": min(t["conventional_minimum_fs"] for t in timing),
        "strict_reserve_limit_fs": min(t["strict_limit_fs"] for t in timing),
        "per_layout": timing,
    }


def verify():
    observed = edges.check()
    require(
        formatted(observed) == (BASE / "summary.json").read_bytes(),
        "different gate summary",
    )
    return summarize(observed, *(deposited(k) for k in ("order", "hold", "limits")))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    result = verify()
    if not args.details:
        result.pop("per_layout")
    print(json.dumps(result, indent=2))
