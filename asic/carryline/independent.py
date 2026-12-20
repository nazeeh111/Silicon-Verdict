"""Independent checks of the carry decision, signs and calibration from reduced reports.

This program needs only the Python standard library. It does not import the
generator, STA reader, BDD implementation or scoring functions. It checks
reported logic populations using the ripple-carry boundary identity.
"""

import csv
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "records"
N = 1 << 32
ENDPOINTS = 3072
TIMING = "8df81f3a402ce4ef2887fb473871d05cf96155ebd8233cf868e2b74a0492d4ec"
SELECTION = "984f9e1f1fce49140fc8a1a7ecf6cacbdeb72c0fcf718f2fc200203877f18cc7"
METHODS = ("default", "neural", "skip8", "stagger")
PANELS = ("carrysquare", "carryflipsquare")


def demand(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads((ROOT / path).read_bytes())


def table(name, sha):
    f = ROOT / name
    demand(
        hashlib.sha256(f.read_bytes()).hexdigest() == sha, "unexpected table " + name
    )
    with f.open(encoding="ascii", newline="") as stream:
        return list(csv.DictReader(stream))


def invert(a, b):
    return sum(
        (a[i] - a[j]) * (b[i] - b[j]) < 0 for i, j in itertools.combinations(METHODS, 2)
    )


def check():
    assessment = read("assessment.json")
    observed = read("support.json")
    data = table("endpoint_pairs.csv", TIMING)
    paths = table("support.csv", SELECTION)
    demand(len(data) == ENDPOINTS and len(paths) == 2 * ENDPOINTS, "wrong row count")
    index = {
        (r["layout"], r["corner"], r["edge"], int(r["lane"]), int(r["bit"])): r
        for r in data
    }
    path = {
        (
            r["layout"],
            r["corner"],
            r["launch"],
            int(r["lane"]),
            int(r["bit"]),
            r["view"],
        ): r
        for r in paths
    }
    demand(len(index) == ENDPOINTS and len(path) == 2 * ENDPOINTS, "repeated rows")
    stats = Counter()
    for layout, corner in itertools.product(PANELS, ("ff", "tt", "ss")):
        product = read(layout + ".json")
        labels = product["methods"]
        raw = read("timing/" + layout + "-" + corner + ".rpt")
        expected = assessment["layouts"][layout]["corners"][corner]
        witnesses = read("support/" + layout + "-" + corner + "-support.json")
        maxima = dict.fromkeys(METHODS, 0)
        for sign in ("rise", "fall"):
            high = dict.fromkeys(METHODS, 0)
            bit31 = {k: [] for k in METHODS}
            signs = set()
            for lane, bit in itertools.product(range(8), range(32)):
                key = (layout, corner, sign, lane, bit)
                a = index[key]
                k = labels[lane]
                limit = int(a["arithmetic_fs"])
                reference = int(a["bypass_fs"])
                demand(
                    a["method"] == k and limit - reference == int(a["paired_fs"]),
                    "endpoint mismatch",
                )
                maxima[k] = max(maxima[k], limit)
                high[k] = max(high[k], limit)
                for view in ("arithmetic", "bypass"):
                    s = path[(*key, view)]
                    j = lane * 32 + bit
                    t = raw[view][sign][j]
                    result = witnesses["conditions"][view + "-" + sign]["rows"][j]
                    demand(
                        int(s["period_fs"])
                        == t["period_fs"]
                        == result["fs"]
                        == (limit if view == "arithmetic" else reference)
                        and t["end"] == j,
                        "wrong timing",
                    )
                    demand(
                        s["end_edge"]
                        == ("rise" if t["end_direction"] == "0" else "fall"),
                        "direction",
                    )
                    population = N * N if view == "bypass" else (N * N) >> bit
                    demand(
                        population == int(s["toggle"])
                        and 0 <= int(s["robust"]) <= int(s["direction"]) <= population,
                        "count",
                    )
                    demand(
                        int(s["robust"]) == int(result["robust"]["count"]),
                        "wrong population",
                    )
                    stats[view + "_unsupported"] += int(int(s["robust"]) == 0)
                    if view == "arithmetic" and bit == 31:
                        # A change at this position requires 31 propagate
                        # columns. Prescribing polarity fixes the remaining
                        # column, leaving exactly one possible B for each A.
                        demand(int(s["robust"]) == N, "incomplete last column")
                        same = s["end_edge"] == sign
                        signs.add(same)
                        demand(
                            int(s["complement"]) == (0 if same else N), "top-bit sign"
                        )
                        bit31[k].append((limit, reference))
            joint = witnesses["conditions"]["arithmetic-" + sign]["joint"]["bit31"][
                "robust"
            ]
            demand(
                int(joint["count"]) == (N if len(signs) == 1 else 0),
                "wrong simultaneous support",
            )
            stats["common_top"] += int(len(signs) == 1)
            stats["registered_top"] += int(
                corner == "tt" and sign == "rise" and signs == {False}
            )
            t = [v["period_fs"] for v in raw["arithmetic"][sign][256:]]
            demand(
                len(t) == 16 and all(y > x for x, y in itertools.pairwise(t)),
                "tap order",
            )
            stats["above"] += sum(w > t[-1] for w in high.values())
            stats["inside"] += sum(t[0] <= w <= t[-1] for w in high.values())
            direct = {k: max(a for a, _ in v) for k, v in bit31.items()}
            paired = {k: max(a - b for a, b in v) for k, v in bit31.items()}
            separate = {k: direct[k] - max(b for _, b in v) for k, v in bit31.items()}
            stats["raw_vs_paired"] += invert(direct, paired)
            stats["separate_vs_paired"] += invert(separate, paired)
        demand(
            maxima == expected["full"]["cost_fs"]
            and min(maxima, key=maxima.get) == "skip8"
            and maxima["neural"] > maxima["skip8"],
            "cost",
        )
        stats["skip8_wins"] += 1
    demand(
        stats["common_top"] == observed["summary"]["arithmetic"]["bit31_joint"] == 7
        and stats["registered_top"] == 0
        and not observed["questions"]["same_registered_complement_typical_rise"]
        and stats["above"] == observed["calibration"]["counts"]["above_last"] == 42
        and stats["inside"] == 6
        and stats["arithmetic_unsupported"] == 11
        and stats["bypass_unsupported"] == 0
        and stats["raw_vs_paired"] == assessment["contrasts"]["raw_vs_paired"] == 15
        and stats["separate_vs_paired"]
        == assessment["contrasts"]["separate_vs_paired"]
        == 4,
        "score discrepancy",
    )
    return dict(stats)


if __name__ == "__main__":
    print(check())
