"""Generate the numerical tables from the public-model replay records."""

import hashlib
import json
from fractions import Fraction as Q
from itertools import pairwise
from pathlib import Path

from paper.paired_build import check as require

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
DATA = ROOT / "clockplan"
NAME = "clock-pairs"
PIN = "59d73f39a394829f57737fcbf3026b846b1a658f"
BASE = "https://github.com/nazeeh111/Silicon-Verdict"
REFS = {
    "prefix": "https://arxiv.org/abs/2205.07000",
    "route": "https://arxiv.org/abs/2305.06917",
    "dense": "https://sites.rutgers.edu/guy-kortsarz/wp-content/uploads/sites/855/2022/07/The-Dense-k-subgraph-problem.pdf",
    "interval": "https://arxiv.org/abs/2611.34089v2",
    "union": "https://arxiv.org/abs/1402.2064",
    "fast": "https://doi.org/10.1109/ATS.2015.26",
    "built": "https://doi.org/10.1109/TCAD.2018.2864255",
    "effi": "https://arxiv.org/abs/1705.04992",
    "trace": "https://github.com/nazeeh111/Trace-RTL-1B/blob/4b6f5437986e57ada72abc386c2e08776866a7ef/prefix/README.md",
    "sta": "https://github.com/The-OpenROAD-Project/OpenSTA",
    "pdk": "https://github.com/IHP-GmbH/IHP-Open-PDK",
    "vt": "https://bricc.ece.vt.edu/equipment_facilities.html",
}
LINKS = {
    BASE,
    BASE + "/tree/" + PIN + "/asic/carrytile/early",
    BASE + "/tree/" + PIN + "/asic/fourway",
}
PAGES = {
    "WindowRows": 2,
    "PanelRows": 5,
    "CompareRows": 5,
    "GateRows": 6,
    "FeedbackRows": 7,
    "ReaderRows": 8,
    "PhaseRows": 9,
}
ANCHORS = (
    "Clock Setting",
    "What a clock can distinguish",
    "The cost of a complete case",
    "Optimality and independent checks",
    "A calibration choice that excludes",
    "What a stopped read can reveal",
    "A plateau in feedback tests",
    "When the period must be observed",
    "An upper bound for every rate",
    "Interpretation and reuse",
    "References",
)
SOURCES = ("outcomes", "existing", "simulation", "raw-case", "sampling", "phase")
DIRECT = 1 << 65


def inputs():
    more = [
        DATA / x
        for x in (
            "reader-plan.md",
            "solve.py",
            "audit.py",
            "sampled.py",
            "study.py",
            "phase.py",
            "targets.py",
            "test_reports.py",
            "test_sampling.py",
            "test_solver.py",
            "test_targets.py",
            "test_existing.py",
            "test_models.py",
            "records.py",
            "sheets.py",
            "demonstrate.py",
            "raw_case.py",
            "opensta.py",
            "existing.py",
            "examples.py",
        )
    ]
    more += [DATA / (k + ".json") for k in SOURCES]
    more += [
        ROOT / x
        for x in (
            "asic/carrytile/early/analysis/periods.json",
            "asic/carrytile/early/analysis/outcomes.json",
            "asic/fourway/records/outcome.json",
            "asic/fourway/records/queries/four/four-result.json",
            "asic/fourway/records/queries/exchange4/exchange4-result.json",
            "output/replication/silicon-verdict-clockplan.pyz",
        )
    ]
    return {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in more
    }


def identity():
    return hashlib.sha256(
        json.dumps(inputs(), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def rows():
    data = {k: json.loads((DATA / (k + ".json")).read_bytes()) for k in SOURCES}
    for code, x in data.items():
        require(
            x["physical"] is x["approved"] is False
            and x["measurements"] == 0
            and x["decision"] == "HOLD",
            code,
        )
    study = data["outcomes"]
    require(
        (study["delivery_fs"], study["model_fs"], study["step_fs"])
        == (25000, 25000, 1000),
        "box",
    )
    a, _b, u, v = study["profiles"]
    require(
        [g["model"] for g in study["profiles"]] == ["b108", "b112", "binary", "signed"],
        "panels",
    )
    labels = ("Adder 108", "Adder 112", "Binary vs. Skew", "Signed vs. Direct")
    panels = []
    for label, r in zip(labels, study["profiles"], strict=True):
        require(
            len(r["disjoint_intervals"]) == r["minimum_settings"]
            and all(x[1] < y[0] for x, y in pairwise(r["disjoint_intervals"])),
            "minimum certificate",
        )
        panels.append(
            [
                label,
                *[
                    r[k]
                    for k in (
                        "cases",
                        "usable_cases",
                        "distinct_windows",
                        "minimum_settings",
                    )
                ],
            ]
        )
        for item in r["budget"].values():
            best = item["best"]["weight"]
            for method in ("best", "greedy", "individual_windows"):
                rec = item[method]
                require(
                    best >= rec["weight"]
                    and Q(rec["fraction"]) == Q(rec["weight"], r["universe_weight"]),
                    "score",
                )
                if r is not a:
                    require(best == rec["weight"], "changed negative control")
    comparisons = [
        [
            k,
            x["best"]["fraction"],
            x["greedy"]["fraction"],
            x["individual_windows"]["fraction"],
        ]
        for k, x in a["budget"].items()
    ]
    feedback = [
        [j, *[g["budget"][str(j)]["best"]["covered"] for g in (u, v)]]
        for j in range(1, 6)
    ]
    require(feedback[-3:] == [[3, 224, 48], [4, 224, 48], [5, 256, 48]], "plateau")
    direct = data["existing"]
    w = [
        direct[k] for k in ("single_weight", "keep_setting_weight", "best_pair_weight")
    ]
    units = [x * 2**23 // DIRECT for x in w]
    require(
        units == [1, 129, 65536]
        and all(x * 2**23 == y * DIRECT for x, y in zip(w, units, strict=True))
        and direct["keep_cases_weight"] == w[1]
        and direct["membership_patterns"] == 65
        and direct["membership_pairs"] == 2138
        and direct["best_single_ranges_fs"] == [[47869000, 47932000]]
        and direct["best_single_settings"] == 64
        and direct["optimal_pairs"] == 4,
        "retention",
    )
    raw = data["raw-case"]
    require(
        raw["minimum"] == 2
        and raw["one_setting"] == 0
        and len(raw["receipt"]["reports"]) == 14
        and raw["error_limit_fs"] == a["budget"]["2"]["max_delivery_fs"] == 26802
        and raw["settings_fs"] == a["budget"]["2"]["best"]["requests_fs"],
        "timing windows",
    )
    windows = [
        [label, *[x // 1000 for x in (row["first_fs"], row["last_fs"], period)]]
        for label, row, period in zip(
            ("Direct", "Neural"), raw["windows"], raw["settings_fs"], strict=True
        )
    ]
    sim = data["simulation"]
    require(
        sim["cases_by_hidden_bits"] == {"0": 29, "1": 10, "2": 14, "3": 10, "4": 15}
        and len(sim["selected"]) == a["usable_cases"]
        and len(sim["negative_controls"]) == 49
        and "c0-k28-q08000000" in sim["selected"]
        and not sim["timing_simulation"],
        "fault controls",
    )
    gate = []
    for phase, label in [("rtl", "Source"), ("mapped", "Mapped"), ("routed", "Routed")]:
        terms = [r[phase] for r in sim["tiers"].values()]
        require(len(terms) == 2, "orders")
        for term in terms:
            if phase != "rtl":
                require(
                    term["counts"]["arithmetic/visible"] == 92
                    and term["counts"]["bypass_held/visible"] == 64,
                    "changed injections",
                )
        gate.append(
            [
                label,
                *[sum(t[k] for t in terms) for k in ("shots", "n_bytes", "injections")],
            ]
        )
    require(
        sum(row[2] for row in gate) == 471744 and sum(row[3] for row in gate) == 2496,
        "simulation total",
    )
    sampled = data["sampling"]
    require(
        sampled["source"] == sim["stimulus_csv_sha256"]
        and sampled["plan"] == inputs()["clockplan/reader-plan.md"]
        and sampled["reader_fs"] == 2000,
        "sampling inputs",
    )
    sample = []
    outcomes = [
        r
        for d in sampled["by_delivery_fs"].values()
        for s in d["rates"].values()
        for r in s["plans"].values()
    ]
    require(
        len(outcomes) == 72
        and sum(r["sampled"]["fraction"] != r["reuse_fraction"] for r in outcomes) == 40
        and sum(
            r["sampled"]["fraction"] != r["symmetric"]["fraction"] for r in outcomes
        )
        == 10,
        "transfer results",
    )
    ra = sampled["by_delivery_fs"]["25000"]["rates"]
    for k in sorted(ra, key=int):
        row = ra[k]["plans"]["two"]
        require(row["reuse_fraction"] == "0", "unsampled plan transfer")
        sample.append([k, row["symmetric"]["fraction"], row["sampled"]["fraction"]])
    phase = data["phase"]
    require(
        phase["old_hits"] == 0
        and phase["phase_cells"] == 74
        and [r["last_error_fs"] for r in phase["step_comparison"]] == [62628, 27054],
        "precision",
    )
    shifts = [
        [r["first_fs"], r["last_fs"], r["last_fs"] - r["first_fs"] + 1, r["fraction"]]
        for r in phase["all_1000_offsets"]
    ]
    require(
        shifts
        == [[0, 197, 198, "1/256"], [198, 306, 109, "1/128"], [307, 999, 693, "1/256"]],
        "shifts",
    )
    tables = {
        "WindowRows": windows,
        "PanelRows": panels,
        "CompareRows": comparisons,
        "GateRows": gate,
        "FeedbackRows": feedback,
        "ReaderRows": sample,
        "PhaseRows": shifts,
    }
    return {k: [[str(x) for x in row] for row in seq] for k, seq in tables.items()}


def generate():
    lines = [r"\newcommand{\RecordID}{" + identity()[:16] + "}"]
    for title, values in rows().items():
        lines.append("\\newcommand{\\" + title + "}{%")
        for row in values:
            lines.append(" & ".join(row) + r"\\")
        lines.append("}")
    return ("\n".join(lines) + "\n").encode("ascii")
