"""Derive tables from the pinned, released projections and their decision records."""

import hashlib
import json
from decimal import Decimal
from fractions import Fraction as Q
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATH = "manufacturing/toggles/"
BASE = ROOT / PATH
PIN = "a38a5ba5ae13331a1ce85d23cb2abefe6f2bb137"
NAME = "signed-fill"
OLD = ("four", "exchange4")
NEW = ("mixed", "swapped")
SOURCE = (
    "plan.md",
    "paired/plan.md",
    "shift/plan.md",
    "shared/plan.md",
    "shared/refinement.md",
    "records/training.json",
    "records/gate-replay.json",
    "paired/radii.json",
    *(f"records/{k}-summary.json" for k in OLD),
    *(f"paired/{k}-result.json" for k in OLD),
    *(f"shift/{k}/{q}.json" for k in NEW for q in ("report", "result")),
    *(
        f"shared/{k}-{q}.json"
        for k in NEW
        for q in ("report", "response", "signals", "direct", "refined")
    ),
)
INPUTS = [PATH + p for p in SOURCE]
REFS = {
    "shin": "www.cs.york.ac.uk/rts/docs/SIGDA-Compendium-1994-2004/papers/2001/dac01/pdffiles/44_3.pdf",
    "kuro": "10.1093/ietfec/e88-a.11.3180",
    "yu": "10.1109/TCAD.2005.853690",
    "kim": "10.1109/TVLSI.2009.2020392",
    "bai": "10.1109/TCAD.2021.3133854",
    "kron": "10.1109/TCSI.2012.2215780",
    "ihp": "github.com/IHP-GmbH/IHP-Open-PDK",
}
ANCHORS = [
    "Abstract",
    "Terminal changes",
    "Held-out",
    "Paired corrections",
    "Geometric transfer",
    "Shared errors",
    "Trial displacement",
    "Integer verification",
    "References",
]


def check(ok):
    if not ok:
        raise ValueError("Unexpected evidence. Review the study and its tables.")


def read(k):
    return json.loads((BASE / (k + ".json")).read_bytes())


def number(q):
    return f"{q:,}"


def fixed(pair, units, decimals=3):
    strings = {format(Decimal(x) / Decimal(units), f".{decimals}f") for x in pair}
    check(len(strings) == 1)
    return next(iter(strings))


def generate():
    commands = []

    def emit(k, v):
        commands.append(r"\newcommand{" + chr(92) + k + "}{" + str(v) + "}")

    def table(k, rows):
        check(rows and len(set(map(len, rows))) == 1)
        emit(
            k,
            (r" \\" + "\n").join(
                " & ".join(number(i) if type(i) is int else i for i in row)
                for row in rows
            )
            + r" \\",
        )

    gates = read("records/gate-replay")["records"]
    wires = [gates[k]["report"] for k in (*OLD, *NEW)]
    check(
        all(
            n["captures"] == 65536
            and n["directed_read_error_rejected" if i < 2 else "rejected_wrong_pin"]
            and not n["physical"]
            for i, n in enumerate(wires)
        )
    )
    emit(
        "PinBits",
        number(sum(r.get("checked_states", r.get("pin_bits")) for r in wires)),
    )
    emit("Readbacks", number(sum(r["guard_reads"] for r in wires)))

    train = read("records/training")["assignments"]
    records = [read("records/" + k + "-summary") for k in OLD]
    for k, t in zip(OLD, records, strict=True):
        check(
            not t["physical"] and not t["approved"] and not t["timing_or_energy_claim"]
        )
        check(
            t["selected"] == train[k]["choice"]
            and t["slices"]["test"]["n"] == 48968
            and t["slices"]["train"]["n"] == 16568
            and t["slices"]["test"]["full_ties"] == 190
            and t["slices"]["single"]["n"] == 2048
            and t["slices"]["all"]["full_ties"] == 256
        )
    check(
        train["four"]["best_numerators"] == list(range(17))
        and train["exchange4"]["best_numerators"] == [7, 8, 9, 10]
    )
    check([r["forecasts_met"]["majority_screen"] for r in records] == [True, False])
    check([r["slices"]["single"]["reversed"] for r in records] == [96, 188])
    check([r["slices"]["all"]["minimax"] for r in records] == [["285"], ["revised"]])
    old = [r["slices"]["test"]["scores"] for r in records]
    cases = [read("shift/" + k + "/result") for k in NEW]
    for k, case in zip(NEW, cases, strict=True):
        checks = read("shift/" + k + "/report")
        check(
            checks["decision"] == "HOLD"
            and not checks["integrated"]
            and not checks["physical"]
        )
        check(
            len(checks["cases"]) == 2
            and all(
                c["markers"] == 0
                and c["matches"]
                == {"reference": True, "width": False, "flipflop": False}
                for c in checks["cases"].values()
            )
        )
        check(
            case["n"] == case["frame"]["moving"] == 65536
            and not case["false_certificates"]
            and case["uniform"] == case["minimax"] == "west"
            and all(case["forecasts"].values())
        )
        check(
            not case["physical"] and not case["approved"] and case["decision"] == "HOLD"
        )
    methods = (
        ("printed", "Printed total"),
        ("incident", "Incident sum"),
        ("diagonal", "Effective diagonal"),
        ("ground", "Clamped free nodes"),
        ("lower", "Lower bound"),
        ("upper", "Upper bound"),
        ("midpoint", "Midpoint"),
        ("fit", "Grid rule"),
    )
    errors = []
    for key, name in methods:
        errors.append(
            [
                name,
                *(r[key]["wrong"] for r in old),
                *(
                    r["policies"]["seven" if key == "fit" else key]["wrong"]
                    for r in cases
                ),
            ]
        )
    table("SelectionRows", errors)
    check(old[1]["fit"]["witness"] == 56865)
    emit(
        "FitError",
        fixed(old[1]["fit"]["worst"], records[1]["units_per_fF"] // 10**6, 4),
    )
    emit(
        "MixedCost",
        fixed(
            cases[0]["policies"]["midpoint"]["maximum"],
            cases[0]["score_unit_per_fF"] // 10**6,
            3,
        ),
    )
    check([r["frame"]["west"] for r in cases] == [63774, 63482])
    paired = [read("paired/" + k + "-result") for k in OLD]
    check(
        all(
            r["false_signs"] == r["false_winners"] == 0 and r["changing"] == 65280
            for r in paired
        )
    )
    groups = [p["certified"] for p in paired] + [c["certificates"] for c in cases]
    stages = (
        ("original", "Separate stars"),
        ("cancel", "Remove common terms"),
        ("single-4", "Separate, four updates"),
        ("paired-0", "Paired, initial"),
        ("paired-1", "Paired, one update"),
        ("paired-2", "Paired, two updates"),
        ("paired-4", "Paired, four updates"),
        ("exact", "Exact difference"),
    )
    table("ProofRows", [[label, *(r[q] for r in groups)] for q, label in stages])
    check(all(r["exact"] == r["paired-4"] for r in groups))
    older = read("paired/radii")["assignments"]
    radii = [older[k]["uniform"]["radius"] for k in OLD] + [
        c["fixed_radius"] for c in cases
    ]
    emit("OldRadius", fixed(radii[0], 10**9))
    emit("SwapRadius", fixed(radii[1], 10**9))
    emit("MixedRadius", fixed(radii[2], 10**9))
    emit("SwappedRadius", fixed(radii[3], 10**9))
    emit("Fragile", fixed(older["exchange4"]["nearest_ranks"]["1"], 10**6, 3))

    reports = [read("shared/" + n + "-report") for n in NEW]
    rows = []
    for p in [10**i for i in range(8)]:
        row = [format(Decimal(p) / 1000, ",f")]
        for r in reports:
            b = r["counts"][str(p)]
            check(sum(b[z] for z in ("stable", "open", "reversible")) == 65536)
            row.extend(
                b[z] for z in ("independent_stable", "stable", "reversible", "open")
            )
        rows.append(row)
    table("RiskRows", rows)
    results = []
    certified = []
    total_new = 0
    total_open = 0
    original = 0
    tests = bus = 0
    for k, r in zip(NEW, reports, strict=True):
        x = read("shared/" + k + "-refined")
        s = read("shared/" + k + "-signals")
        status = r["counts"]["10000000"]
        check(
            r["uniform"]["winner"] == "west"
            and r["uniform"]["outcomes"]["10000000"]["shared"] == "stable"
        )
        check(
            not r["physical"]
            and not r["approval"]
            and not x["approved"]
            and not x["measurements"]
        )
        check(
            x["signals"]
            == hashlib.sha256(
                (BASE / f"shared/{k}-signals.json").read_bytes()
            ).hexdigest()
        )
        check(
            x["recentered"] == 0
            and sorted(map(int, x["cases"])) == s["order"]
            and len(s["order"]) == status["open"]
        )
        tests += s["signal_bits"]
        bus += s["bus_checks"]
        new = sum(c["bands"]["lower"][0] > 0 for c in x["cases"].values())
        alt = sum(c["bands"]["feasible"][1] < 0 for c in x["cases"].values())
        check(
            new + alt == status["open"]
            and x["counts"] == {"stable": new, "reversible": alt, "open": 0}
        )
        total_open += status["open"]
        total_new += new
        count = new + status["stable"]
        certified.append(count)
        original += r["counts"]["1000000"]["stable"]
        results.append([k.title(), status["open"], new, alt, count, 65536 - count])
        uniform = r["uniform"]["row"]
        lb = Q(-uniform[1]) - Q(uniform[3], 100) - Q(uniform[7], 9900)
        check(lb > 0)
        emit(k.title() + "Total", f"{int(lb // 10**13):,}")
    table("ResolutionRows", results)
    for name, n in [
        ("SharedCount", sum(certified)),
        ("ThousandCount", original),
        ("ChangedCases", total_open),
        ("NewStable", total_new),
        ("NewFlips", total_open - total_new),
        ("ExtraTests", tests),
        ("ExtraReads", bus),
    ]:
        emit(name, number(n))
    return ("\n".join(commands) + "\n").encode("ascii")
