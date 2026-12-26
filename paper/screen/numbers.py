"""Derive the tables of the stopping study from frozen digital evidence."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN = "ce0f0ef667caad533f81dbcb3799833ca717322c"
NAME = "stopping-costs"
A = "fpga/stopped/sites/pairs/adaptive/"
FILES = [
    "study.json",
    "context.json",
    "live/returns/drivers.json",
    "live/schedule.json",
    "remap/records/four/score.json",
    "remap/records/exchange4/score.json",
    "remap/ports/comparison.json",
    "remap/fixed.json",
    "remap/guard-forecasts.json",
    "remap/edges/costs.json",
    "remap/edges/precheck/returns/summary.json",
    "remap/edges/boundary/result.json",
    "remap/edges/boundary/records/jobs.json",
    "plan.md",
    "stopping-plan.md",
    "transfer-plan.md",
    "choices.txt",
    "optimal.cc",
    "audit.cc",
    "lower.py",
    "live/plan.md",
    "remap/sequence.json",
    "remap/fixed.py",
    "remap/guard-plan.md",
    "remap/ports/check.py",
    "remap/ports/four.json",
    "remap/ports/exchange4.json",
    "remap/edges/trial-plan.md",
    "remap/edges/verify.py",
    "remap/edges/boundary/plan.md",
    "remap/edges/boundary/certificate.py",
    "remap/edges/boundary/induction.py",
    "remap/edges/boundary/formal.py",
    "remap/edges/boundary/relation.py",
    "remap/edges/boundary/passive.py",
    "remap/edges/boundary/evidence.py",
    "remap/edges/precheck/returns/original.xz",
    "remap/edges/boundary/records/original.txt",
    "remap/edges/precheck/returns/exchanged.xz",
    "remap/edges/boundary/records/exchanged.txt",
    "remap/edges/precheck/returns/remap.xz",
    "remap/edges/boundary/records/remap.txt",
    "remap/edges/precheck/returns/remap_exchange.xz",
    "remap/edges/boundary/records/remap_exchange.txt",
]
INPUTS = [A + path for path in FILES]
REFS = {
    "moret": "10.1137/0906067",
    "trees": "10.1007/978-3-642-02927-1_19",
    "ye": "10.1109/TCAD.2015.2459046",
    "feige": "10.1007/s00453-004-1110-5",
    "larsson": "10.1007/s10836-005-4597-z",
    "hamming": "10.1002/j.1538-7305.1950.tb00463.x",
    "mapping": "10.1109/ICFPT59805.2023.00021",
    "refine": "1509.08251",
    "yosys": "yosyshq.readthedocs.io",
    "ice": "prjicestorm.readthedocs.io",
}
ANCHORS = [
    "Stopping costs",
    "The four images",
    "A binary obstruction",
    "The cost of early stopping",
    "A change of implementation",
    "Following a gate",
    "Why a second edge",
    "What the controller saw",
    "When can a control error persist",
    "The minimum including control errors",
    "Limits of the result",
    "References",
]


def check(cond, reason):
    if not cond:
        raise ValueError(reason)


def load(path):
    check(path in FILES, "untracked input")
    doc = json.loads((ROOT / A / path).read_bytes())
    check(
        doc.get("physical", False) is False and doc.get("approved", False) is False,
        "evidence class",
    )
    return doc


def rows(name, body):
    lines = ["\\newcommand{\\" + name + "}{"]
    for row in body:
        lines.append(
            " & ".join(str(v) if not isinstance(v, int) else f"{v:,}" for v in row)
            + r" \\"
        )
    return "\n".join([*lines, "}\n"])


def adaptive():
    baseline = load("study.json")
    policies = baseline["methods"]
    table = []
    for k, title in (
        ("joint", "Minimum sum"),
        ("healthy", "Early healthy"),
        ("greedy", "Greedy"),
        ("short", "Short list"),
        ("order", "Ranked list"),
        ("protected", "Erasure list"),
    ):
        d = policies[k]["all"]
        c = d["clean"]
        r = d["one_loss"]
        check(
            c["classes"]["population"] == 912 and c["labels"]["population"] == 1724,
            "original populations",
        )
        table.append(
            (
                title,
                c["classes"]["max"],
                c["classes"]["sum"],
                c["labels"]["sum"],
                r["classes"]["max"] or "---",
                r["classes"]["sum"] or "---",
                r["classes"]["unresolved"],
            )
        )
    check(
        len(baseline["one_unflagged_wrong_word"]["wrong_labels"]) == 72,
        "word substitution",
    )
    clean = policies["joint"]["all"]["clean"]["classes"]
    check(
        clean["sum"] == sum(int(k) * v for k, v in clean["stops"].items()) == 1942,
        "clean cost",
    )
    returns = load("live/returns/drivers.json")
    actual = returns["summary"]
    before = load("live/schedule.json")
    check(
        all(actual[k] == before[k] for k in ("paths", "transactions"))
        and before["erasures"] == actual["losses"] == 6870,
        "stream counts",
    )
    check(
        actual["transactions"] * 296 == 8929728
        and actual["probes_after_first_rejection"] == 18277,
        "wire totals",
    )
    live = []
    for k, title in (
        ("joint.clean", "Minimum, clean"),
        ("healthy.clean", "Early, clean"),
        ("joint.loss", "Minimum, loss"),
        ("healthy.loss", "Early, loss"),
    ):
        item = returns["groups"][k]
        live.append(
            (
                title,
                item["paths"],
                item["transactions"],
                item["unique_label_paths"],
                item["first_arithmetic"] + item["first_control"],
                item["probes_after_first_rejection"],
            )
        )
    check(
        [sum(v[i] for v in live) for i in range(1, 6)]
        == [10318, 30168, 3954, 10057, 18277],
        "path accounting",
    )
    return rows("Trees", table) + rows("Live", live)


def transfer():
    data = [load("remap/records/" + k + "/score.json") for k in ("four", "exchange4")]
    table = []
    for k, title, depth in (
        ("joint", "Minimum sum", 5),
        ("healthy", "Early healthy", 5),
        ("greedy", "Greedy", 5),
        ("short", "Short list", 5),
        ("order", "Ranked list", 5),
        ("protected", "Erasure list", 5),
        ("protected", "Erasure list", 8),
    ):
        entries = [v["strategies"][k]["at_budget"][depth - 1]["classes"] for v in data]
        total = [
            sum(e[x] for e in entries)
            for x in ("singleton", "collision", "unsupported", "probes")
        ]
        check(sum(total[:3]) == 850, "transfer denominator")
        table.append((title, depth, *total))
    cmp = load("remap/ports/comparison.json")["images"]
    same = []
    for code, title in (("four", "First"), ("exchange4", "Exchanged")):
        doc = cmp[code]
        check(
            doc["all_ten_agree"] and doc["structure"]["verified"]["registers"] == 533,
            "hardware model",
        )
        v = doc["structure"]["verified"]
        counts = doc["translated_rows"]
        result = [
            sum(r[k] for r in counts.values())
            for k in (
                "equal_without_translation",
                "coincident_equal",
                "equal_with_translation",
            )
        ]
        check(result[-1] * 65536 * 10 == doc["bytes"], "incomplete sweep")
        same.append((title, v["sites"], v["renumbered"], v["truth_rows"], *result))
    check(
        sum(d[-1] for d in same) == 1446 and sum(d[-3] for d in same) == 147,
        "renumbered responses",
    )
    fixed = load("remap/fixed.json")
    check(
        [len(x) for x in fixed["inputs_by_distance"].values()] == [6, 8, 12]
        and len(fixed["disjoint"]) == 4,
        "distance bounds",
    )
    events = load("remap/guard-forecasts.json")
    check(
        events["questions"] == [79, 57, 107, 28, 266]
        and events["supplement"]["successful_singles"] == 8192,
        "one-edge inputs",
    )
    return rows("Transfer", table) + rows("Mapping", same)


def screen():
    cost = load("remap/edges/costs.json")["optima"]["labels"]
    actual = load("remap/edges/precheck/returns/summary.json")
    proof = load("remap/edges/boundary/result.json")
    jobs = load("remap/edges/boundary/records/jobs.json")
    check(
        actual["simulated_bytes"] == 296 * proof["minimum_transactions"] == 1119472,
        "stopping count",
    )
    check(
        proof["order"] == cost["order"] and cost["labels"]["cost"] == 3822,
        "frozen list",
    )
    words = []
    for x in proof["order"]:
        a = x % 256
        q = x // 256
        res = [x, a, q]
        for _ in range(3):
            q = (21 * a + 25 * q) % 256
            res.append(f"{q:02X}")
        words.append(res)
    observations = []
    for code, item, counts in zip(
        ("First", "Exchange", "LUT", "LUT exchange"),
        proof["images"],
        actual["images"],
        strict=True,
    ):
        s = counts["counts"]
        check(
            s["paths"] == item["labels"]
            and s["transactions"] == item["cost"]
            and s["pass"] == item["accepted"],
            "observed cost",
        )
        check(
            s["projection_errors"] == 0 and counts["image"] == item["name"],
            "wrong image",
        )
        check(
            set(item["induction"]["assignments_at_contradiction"])
            == {f"{i:04b}" for i in range(16)} - {"1110"},
            "incomplete induction",
        )
        check(
            jobs["images"][item["name"]]["induction"]["signals"]
            == item["induction"]["signals"],
            "probe identity",
        )
        observations.append(
            (
                code,
                s["paths"],
                s["arithmetic"],
                s["both"],
                s["control"],
                s["pass"],
                s["transactions"],
            )
        )
    check(
        proof["detected"] == 3117
        and proof["population"] == 3170
        and proof["minimum_addresses"] == 3,
        "scope",
    )
    check(proof["projection"]["triples"] == 8388608, "counting")
    budgets = []
    for start, extensions, end in proof["projection"]["strictly_cheaper"]:
        check(extensions == start * 65536, "compressed lower check")
        budgets.append((start, extensions, end))
    check(
        proof["projected_cost"] + 9 * proof["all_passes"] + proof["other_first_stops"]
        == 3782,
        "decomposition",
    )
    return (
        rows("Words", words)
        + rows("Observed", observations)
        + rows("Frontier", budgets)
    )


def generate():
    check(len(INPUTS) == len(set(INPUTS)), "duplicate source")
    return (adaptive() + transfer() + screen()).encode("ascii")
