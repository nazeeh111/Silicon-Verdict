"""Compute the stopped-clock paper's tables from immutable trial and proof files."""

import hashlib
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN = "44b36ab151316367bff9c0593637441dab5e09d2"
NAME = "stopped-clock"
R = "bench/fourway/identity/"
P = "bench/preload/"
S = P + "spread/"
A = "asic/fourway/records/"
W = (4794, 6558, 23709, 65357)
UNIFORM = [
    f"{mode}-{kind}.json" for mode in ("mixed", "swapped") for kind in ("rtl", "gates")
]
INPUTS = [
    *(
        R + k
        for k in (
            "plan.md",
            "decision-plan.md",
            "choices.json",
            "schedule.json",
            "logic.json",
            "identity.sv",
            "decision.py",
            "verify_choices.py",
            "carrier.py",
            "reader.py",
            "formal.py",
            "signatures.py",
        )
    ),
    *(A + k for k in ("four/four.json", "exchange4/exchange4.json", "outcome.json")),
    *(
        P + k
        for k in (
            "plan.md",
            "cycle.bin",
            "baselines.json",
            "costs.json",
            "uniform.json",
            "verify.py",
            "program.py",
            "oracle.py",
            *UNIFORM,
        )
    ),
    *(
        S + k
        for k in (
            "plan.md",
            "summary.json",
            "certificate.py",
            "streams.json",
            "fewest-gate.json",
            "most-gate.json",
        )
    ),
    *(S + f"word-{n}.{suffix}" for n in W for suffix in ("bin", "txt")),
    "characterization/shuttle27/space/slots.csv",
    "manufacturing/toggles/mixture/thresholds.csv",
]
REFS = {
    "test": "10.1145/988952.988976",
    "hk": "10.1137/0202019",
    "many": "10.4230/LIPIcs.ESA.2020.66",
    "labels": "10.1109/TEST.1989.82278",
    "vehicle": "https://www.tinytapeout.com/chips/ttihp26b/tt_um_echoworld424_tpv",
    "shuttle": "https://github.com/TinyTapeout/tinytapeout-ihp-27a/tree/d2564eee50648a822456d362fdb3c50166b078f8",
}
ANCHORS = [
    "What can a stopped-clock test certify?",
    "How labels change the decision",
    "Four, six or eight challenges",
    "The limit of a functional test",
    "Pricing an exhaustive test",
    "Lower bounds that include every visit",
    "What the savings mean at the interface",
    "Evidence and reproduction",
]


def check(ok):
    if not ok:
        raise ValueError("review the arithmetic evidence")


def read(path):
    check(path in INPUTS)
    return json.loads((ROOT / path).read_bytes())


def hashfile(path):
    check(path in INPUTS)
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def static():
    summary = read(A + "outcome.json")
    decisions = read(R + "choices.json")
    names = decisions["methods"]
    check(names == ["direct", "signed", "binary", "skew"])
    table = []
    for mode, label in (("four", "Primary"), ("exchange4", "Exchanged")):
        doc = read(A + mode + "/" + mode + ".json")
        for lib, text in (("ff", "Fast"), ("tt", "Typical"), ("ss", "Slow")):
            cells = doc["answers"]["static"][lib]["registers"]["held_max"]
            lanes = [
                max(cells[str(j)]["fs"] for j in range(8 * k, 8 * k + 8))
                for k in range(6, 14)
            ]
            record = summary["layouts"][mode]["static"][lib]
            mapping, times = decisions["vectors"][mode + "/" + lib]
            check(times == lanes and record["clear"])
            for j, g in enumerate(mapping):
                check(j + 6 in record["groups"][names[g]])
            scores = [
                max(v for g, v in zip(mapping, lanes, strict=True) if g == role)
                for role in range(4)
            ]
            best = min(scores)
            check(
                scores.index(best) == (1 if mode == "four" else 2)
                and sorted(scores)[1] - best > 50000
            )
            row = [label, text]
            for v in scores:
                cell = f"{v / 1000:,.3f}"
                row.append(r"\textbf{" + cell + "}" if v == best else cell)
            table.append(row)
    return table


def losses():
    data = read(R + "choices.json")
    table = []
    for key, desc in (
        ("released/any", "Two maps, any"),
        ("duplicated/any", "All maps, any"),
        ("duplicated/balanced", "All maps, balanced"),
        ("duplicated/issued", "All maps, issued"),
    ):
        case = data["curves"][key]
        rows = case["budgets"][:7]
        costs = []
        for n, item in enumerate(rows):
            outcomes = [
                v for a in item["per_table"].values() for v in a["radius"].values()
            ]
            check(
                item["packets"] == n
                and len(outcomes) == 12
                and all(min(v["all_costs_fs"]) == v["loss_fs"] for v in outcomes)
            )
            cost = max(v["loss_fs"] for v in outcomes)
            check(item["max_loss_fs"] == cost)
            costs.append(cost)
        check(len(set(costs[:4])) == 1 and costs.index(0) == case["zero_at"])
        table.append([desc, *[f"{n / 1000:.3f}" if n else "0" for n in costs[3:]]])
    four = data["curves"]["duplicated/any"]["budgets"][4]
    exposed = four["per_table"]["exchange4/ss"]
    check(four["masks"] == [2] * 4 and exposed["maps"] == 90)
    check(
        exposed["radius"]["25000"]["loss_fs"] == 355550
        and exposed["radius"]["25000"]["binary_fs"] == 879800
    )
    z = tuple(map(int, "10012332"))
    a, v = data["vectors"]["exchange4/ss"]
    check(all((i == 1) == (j == 1) for i, j in zip(z, a, strict=True)))
    t = [max(x for i, x in zip(z, v, strict=True) if i == r) for r in range(4)]
    check([t[1] + 25000, t[2] + 25000, t[3] - 25000] == [4257860, 4782110, 3902310])
    check(sum(len(row["budgets"]) for row in data["curves"].values()) == 46)
    return table


def signatures():
    s = read(R + "schedule.json")
    masks = s["reader"]["masks"]
    check(masks == [3, 3, 12, 5, 10, 6, 9, 12])
    table = []
    for j, name in enumerate(("direct", "signed", "binary", "skew", "hold", "update")):
        word = [int(bool(m & (1 << j))) if j < 4 else j - 4 for m in masks]
        check(s["words"][name] == [28 if x else 2 for x in word])
        table.append([name.capitalize(), *map(str, word)])
    check(
        min(
            sum(x != y for x, y in zip(a[1:], b[1:], strict=True))
            for a, b in combinations(table, 2)
        )
        == 4
    )
    check(
        s["diagnoses"] == 6 * (9 + 255 * 8 * 8)
        and s["linear_runs"] == {"2": 1872, "3": 16464, "4": 11904}
    )
    logic = read(R + "logic.json")
    check(
        logic["equivalent_after_single_substitution"]
        and logic["arithmetic_responses"] == 262144
    )
    slots = (
        (ROOT / "characterization/shuttle27/space/slots.csv")
        .read_text()
        .splitlines()[1:]
    )
    check(
        Counter(int(r.split(",")[2]) for r in slots) == {21: 6, 23: 8}
        and len(slots) == 14
    )
    return table


def cycles():
    parent = read(P + "costs.json")
    u = parent["uniform"]
    check(not parent["physical"] and not parent["approved"] and u["gap"] == 0)
    raw = (ROOT / (P + "cycle.bin")).read_bytes()
    check(hashfile(P + "cycle.bin") == parent["proof_sha256"] and len(raw) == 3 * 65536)
    prices = raw[2::3]
    check(sum(v % 4 for v in prices) == 380 and sum(v // 4 for v in prices) == 31953)
    n = 0
    hist = Counter()
    seen = set()
    for _ in range(65536):
        check(n not in seen)
        seen.add(n)
        b, a = divmod(n, 256)
        p = (a * b) ^ 53257
        f = (37 * a + 45 * b) % 256
        n = int.from_bytes(raw[3 * n : 3 * n + 2], "little")
        q, r = divmod(n, 256)
        hist[(p % 256 != r) + (p // 256 != q) + (f != q)] += 1
    check(
        n == 0
        and hist == {0: 16, 1: 32301, 2: 33219}
        and u["equal_high_and_filter"] == 278
        and u["distinct_excess_edges"] == 201682
        and u["data_writes"] == 98739
    )
    full = read(P + "baselines.json")["controls"]
    rows = []
    for k, s in (
        ("full", "Always write all three"),
        ("binary", "Increasing word"),
        ("gray", "Reflected Gray code"),
        ("shuffled", "Seeded shuffle"),
        ("filter", "Preserve filter input"),
        ("greedy", "Greedy reuse"),
        ("optimum", "Certified cycle"),
    ):
        a = full[k]
        check(
            a["cyclic_edges"] == a["data_writes"] + 3 * 65536
            and a["stopped_bytes"] == 4194336
        )
        rows.append([s, f"{a['data_writes']:,}", f"{a['cyclic_edges']:,}"])
    return rows


def spread():
    s = read(S + "summary.json")
    check(
        s["unresolved"] == 0
        and s["certified_integers"] == 1048580
        and all(s["tests"].values())
    )
    rows = []
    params = {4794: (308, 308), 6558: (228, 228), 23709: (269, 269), 65357: (432, 440)}
    for w in W:
        entry = next(item for item in s["word_reports"] if item["word"] == w)
        k, peak = params[w]
        check(entry["saturation"] == k and entry["total_saved"] == peak)
        check(
            hashfile(S + f"word-{w}.bin") == entry["price_sha256"]
            and hashfile(S + f"word-{w}.txt") == entry["edits_sha256"]
        )
        price = (ROOT / (S + f"word-{w}.bin")).read_bytes()
        terms = []
        for i in range(0, len(price), 65536):
            line = price[i : i + 65536]
            terms.append(
                [sum(x // 4 + x % 4 for x in line), line[w] // 4 + line[w] % 4]
            )
        check(terms == entry["lines"])
        formula = (
            r"$\min(2k,k+8,440)$" if w == 65357 else r"$\min(k," + str(peak) + ")$"
        )
        rows.append([f"{w:,}", formula, str(k), str(entry["joins"])])
    cells = [v for v in s["cells"] if v["extra"] > 0]
    check(len(cells) == 38 and len(s["cells"]) == 49)
    fractions = []
    for row in cells:
        k = row["extra"]
        w = row["repeated_word"]
        saving = min(2 * k, k + 8, 440) if w == 65357 else min(k, params[w][1])
        check(
            row["saved_writes"] == saving
            and row["grouped_edges"] == 295347 + 6 * k
            and row["separated_edges"] == 295347 + 6 * k - saving
            and saving > 0
        )
        fractions.append((saving, row["grouped_edges"]))
    check(
        (440, 301323) in fractions
        and all(s * 301323 <= 440 * n for s, n in fractions)
        and min(r["saved_writes"] for r in cells) == 228
    )
    return rows


def scans():
    labels = ["Uniform", "Fewest saved", "Most saved"]
    rows = []
    for label, files in zip(
        labels,
        [[P + x for x in UNIFORM], [S + "fewest-gate.json"], [S + "most-gate.json"]],
        strict=True,
    ):
        group = [read(x) for x in files]
        r = group[0]
        check(
            all(
                item["readback"] == r["reply_bytes"]
                and item["physical"] is False
                and item["decision"] == "HOLD"
                and len(item["injected"]) == 4
                for item in group
            )
        )
        n, e, b = r["n_launches"], r["edges"], r["read_bytes"]
        check(b == 64 * n + 32 and e + b == r["records"])
        rows.append([label, f"{n:,}", f"{e - 4:,}", f"{b:,}", str(len(files))])
    check(sum(int(i[3].replace(",", "")) * int(i[4]) for i in rows) == 26784960)
    return rows


def generate():
    values = []
    for key, fn in (
        ("StaticRows", static),
        ("LossRows", losses),
        ("MaskRows", signatures),
        ("CycleRows", cycles),
        ("SpreadRows", spread),
        ("ScanRows", scans),
    ):
        table = "\n".join(" & ".join(row) + r" \\" for row in fn())
        values.append(r"\newcommand{" + "\\" + key + "}{%\n" + table + "%\n}")
    for key, count in (
        ("PacketSaving", 100 * (393216 - 295347) / (393216 + 4 + 4194336)),
        ("EdgeSaving", 100 * (393216 - 295347) / 393216),
        ("RepeatSaving", 44000 / 301323),
    ):
        values.append(r"\newcommand{" + "\\" + key + "}{" + f"{count:.3f}" + r"\%}")
    return ("\n".join(values) + "\n").encode("ascii")


if __name__ == "__main__":
    print(generate().decode("ascii"))
