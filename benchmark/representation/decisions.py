"""Immutable choices from five preparation records per task. No routed inputs."""

import re
from itertools import combinations

import frame as f
from frame import METHODS, F, require

# isort: split
import judgment


def features(task, name, ideal):
    code = f.ops(*f.task(task), name)
    return f.features(code, ideal["period_fs"], ideal["limit_violations"])


def choices(book, prepared):
    groups = book["sample"] + book["stress"]
    expected = {k + "_" + m for k in groups for m in METHODS}
    require(set(prepared) == expected, "unbalanced map panel")
    result = {}
    weights = list(map(F, book["beta_fs"]))
    for k in groups:
        fields = {a: {} for a in ("ideal", "calibrated", "ticks", "depth", "fpga")}
        corrections = {}
        for m in METHODS:
            record = prepared[k + "_" + m]
            entry = record["map"]
            ideal = entry["ideal"]
            ice = record["fpga"]
            judgment.timing(ideal)
            require(
                entry["rtl"] == book["programs"][k][m]["source"] == ice["rtl_sha256"]
                and (entry["task"], entry["method"])
                == (k, m)
                == (ice["task"], ice["method"])
                and entry["proof"] is True
                and ice["sat"] == "pass"
                and entry["mapped"] == record["identities"]["base"]
                and set(record["identities"]) == set(f.ORDER)
                and len(set(record["identities"].values())) == 4
                and all(
                    isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v)
                    for v in record["identities"].values()
                )
                and all(
                    type(ice[key]) is int and ice[key] > 0
                    for key in (
                        "ticks",
                        "depth",
                        "route_ps",
                        "seed_11_ps",
                        "seed_29_ps",
                        "seed_47_ps",
                    )
                )
                and ice["route_ps"]
                == sorted(ice[f"seed_{s}_ps"] for s in (11, 29, 47))[1],
                "unassigned input",
            )
            adjustment = f.dot(weights, features(k, m, ideal))
            fields["ideal"][m] = ideal["period_fs"]
            fields["calibrated"][m] = ideal["period_fs"] + adjustment
            for col, label in (
                ("ticks", "ticks"),
                ("depth", "depth"),
                ("fpga", "route_ps"),
            ):
                fields[col][m] = ice[label]
            corrections[m] = str(adjustment)
        result[k] = {
            "adjustment_fs": corrections,
            "calibrated_fs": {m: str(v) for m, v in fields["calibrated"].items()},
            "pick": {a: min(METHODS, key=x.get) for a, x in fields.items()},
            "pairs": {
                a + "+" + b: min([a, b], key=fields["ideal"].get)
                for a, b in combinations(METHODS, 2)
            },
        }
    return result
