"""Independent standard-library check of the published arithmetic and tap decisions."""

import csv
import hashlib
import itertools
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "records"
ID = "d16e49c675e0ea69a3fc3d7ca2b520712b4dbe94032b6894387055426d5e002a"
GROUPS = {
    "span": ("carryspan", "carryflipspan"),
    "space": ("carryspace", "carryflipspace"),
}
CORNERS = ("ff", "tt", "ss")
METHODS = ("default", "neural", "skip8", "stagger")
N = 1 << 32


def require(flag, message):
    if not flag:
        raise ValueError(message)


def read(p):
    return json.loads((ROOT / p).read_bytes())


def data():
    table = ROOT / "cases.csv"
    require(hashlib.sha256(table.read_bytes()).hexdigest() == ID, "different cases")
    with table.open(encoding="ascii", newline="") as h:
        rows = list(csv.DictReader(h))
    items = {
        (r["layout"], r["corner"], r["launch"], int(r["lane"]), int(r["bit"])): r
        for r in rows
    }
    require(len(items) == len(rows) == 4608, "pair inventory")
    return items


def check():
    bank = data()
    reference = read("comparison.json")
    require(
        reference["physical"] is reference["approved"] is False
        and reference["decision"] == "HOLD",
        "claim",
    )
    answer = {}
    for group, layouts in GROUPS.items():
        stats = Counter()
        slots = 4 if group == "span" else 8
        levels = {}
        selected = reference["groups"][group]
        least_step = None
        smallest_gap = None
        for mode, corner in itertools.product(layouts, CORNERS):
            record = read("timing/" + mode + "-" + corner + ".rpt")
            costs = dict.fromkeys(METHODS, 0)
            expected = selected["observations"][mode][corner]
            for sign in ("rise", "fall"):
                a = record["arithmetic"][sign]
                b = record["bypass"][sign]
                width = 32 * slots
                require(
                    len(a) == len(b) == width + 16 and a[width:] == b[width:],
                    "bad tap joins",
                )
                edge = dict.fromkeys(METHODS, 0)
                top = []
                for lane, bit in itertools.product(range(slots), range(32)):
                    index = lane * 32 + bit
                    row = bank[(mode, corner, sign, lane, bit)]
                    x, y = a[index], b[index]
                    require(
                        row["pair"] == group
                        and x["end"] == y["end"] == index
                        and int(row["arithmetic_fs"]) == x["period_fs"]
                        and int(row["bypass_fs"]) == y["period_fs"]
                        and int(row["paired_fs"]) == x["period_fs"] - y["period_fs"]
                        and int(row["residual_fs"])
                        == x["period_fs"] - x["last_stage_fs"],
                        "period join",
                    )
                    method = row["method"]
                    edge[method] = max(edge[method], x["period_fs"])
                    costs[method] = max(costs[method], x["period_fs"])
                    valid, cal, same = [
                        int(row[k]) for k in ("arithmetic", "bypass", "paired")
                    ]
                    require(
                        max(0, valid + cal - N * N) <= same <= min(valid, cal)
                        and valid <= 1 << (63 - bit),
                        "population",
                    )
                    stats["paths"] += 1
                    stats["universal_bypass"] += int(cal == N * N)
                    stats["unsupported_arithmetic"] += int(valid == 0)
                    stats["no_pair"] += int(same == 0)
                    if bit == 31:
                        same_sign = int(row["end"]) == int(sign == "fall")
                        require(
                            row["xor"] == ("7fffffff" if same_sign else "ffffffff"),
                            "mask",
                        )
                        top.append((valid, same_sign))
                        stats["bit31"] += 1
                        stats["rule_all"] += int(valid == N)
                        stats["paired_all"] += int(same == N)
                calls = None if min(t[0] for t in top) < N else len({t[1] for t in top})
                require(
                    calls == expected["signs"][sign]["coverage_calls"], "broadcast need"
                )
                taps = [r["period_fs"] for r in a[width:]]
                gap = min(min(edge.values()) - taps[0], taps[-1] - max(edge.values()))
                smallest_gap = gap if smallest_gap is None else min(smallest_gap, gap)
                step = min(y - x for x, y in itertools.pairwise(taps))
                least_step = step if least_step is None else min(least_step, step)
                stats["taps_strict"] += int(step > 0)
                stats["within_range"] += sum(
                    taps[0] + 50_000 < u < taps[-1] - 50_000 for u in edge.values()
                )
                stats["above_last"] += sum(u > taps[-1] for u in edge.values())
            levels[mode, corner] = costs
            require(
                expected["full"]["cost_fs"] == costs
                and min(costs, key=costs.get) == "skip8",
                "decision",
            )
        for k, v in stats.items():
            require(selected["counts"][k] == v, "different count " + k)
        flips = Counter()
        for corner in CORNERS:
            first, second = (levels[m, corner] for m in layouts)
            for i, j in itertools.combinations(METHODS, 2):
                diff = [x[j] - x[i] for x in (first, second)]
                if diff[0] * diff[1] < 0:
                    flips[i + "/" + j] += 1
                    got = selected["reversals"][corner][i + "/" + j]
                    require(
                        [got["first_fs"], got["second_fs"]] == diff
                        and got["strict"] is (min(map(abs, diff)) > 50_000),
                        "contrast",
                    )
            require(
                len(selected["reversals"][corner])
                == sum(
                    (first[i] - first[j]) * (second[i] - second[j]) < 0
                    for i, j in itertools.combinations(METHODS, 2)
                ),
                "spurious reversal",
            )
        answer[group] = {
            "counts": dict(stats),
            "flips": dict(flips),
            "min_step": least_step,
            "min_gap": smallest_gap,
        }
    return answer


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
