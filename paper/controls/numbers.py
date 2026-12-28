"""Generate the article from the pinned decisions, endpoint classes and response streams."""

import csv
import hashlib
import io
import json
import zlib
from collections import Counter
from fractions import Fraction as F
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN = "59a9876fb4ad3565ab235ae3e35a262c93554e84"
NAME = "adder-rankings"
P = "asic/carrytile/bypass/"
REC = P + "records/"
BENCH = "bench/carrytile/records/selector/"
ORDER = ("carrytile", "carryfliptile")
MODES = tuple(a + "-" + b for a in ORDER for b in ("tagged", "matched"))
LABELS = (
    "Original tagged",
    "Original matched",
    "Exchanged tagged",
    "Exchanged matched",
)
TAGS = ("D", "tagged", "matched")
CORNERS = ("ff", "tt", "ss")
N = 2**65
FOCUS = "carrytile-matched"
INPUTS = (
    [
        P + file
        for file in (
            "pin-support.md",
            "pin-results.md",
            "pin_logic.py",
            "pin_sample.py",
            "pin_support.py",
            "records/directions/logic/support.json",
            "records/directions/logic/paths.csv.z",
            "records/directions/logic/classes.csv.z",
            "lane_binding/binding.json",
            "lane_binding/counterexample.py",
            "sequence_proof/transaction.v",
            "crossed.md",
            "crossed.json",
            "population.md",
            "directions.md",
            "design.py",
            "cross_score.py",
            "population.py",
            "directional.py",
            "direction_audit.py",
            "direction_stats.py",
            "pins.json",
            "records/maps/proof.json",
            "records/crossed/choices.csv",
            "records/crossed/results.json",
            "records/crossed/pins.json",
            "records/placement.json",
            "records/crossed/placement.json",
            "records/crossed/previous/placement.json",
            "records/population/summary.json",
            "records/population/classes.csv",
            "records/timing/endpoints.csv.z",
            "records/directions/classes.csv",
            "records/directions/population.json",
            "records/directions/review.json",
            "records/directions/replies.zip",
            "records/directions/slots.csv.z",
        )
    ]
    + [REC + m + "-delivery.json.z" for m in MODES]
    + [
        BENCH + m + "/" + engine + ext
        for m in MODES[1::2]
        for engine in ("rtl", "mapped")
        for ext in (".json", ".bin.z")
    ]
    + [
        "bench/carrytile/selector.py",
        "bench/carrytile/selector_scan.py",
        "bench/carrytile/selector_tb.sv",
        "characterization/cmos5l.json",
        "benchmark/trace/README.md",
        "asic/carrytile/registered.json",
    ]
)
REFS = {
    "prefix": "2205.07000v1",
    "robust": "2612.09567",
    "decisions": "1710.08005v5",
    "test": "23_4.pdf",
    "symbolic": "2608.04036",
    "sampling": "10.1080/01621459.1952.10483446",
    "sta": "openroad/sta/README.html",
    "data": "2110.11292",
    "trace": "4b6f5437986e57ada72abc386c2e08776866a7ef",
}
ANCHORS = [
    "Two changes of sign",
    "The test circuit",
    "Twelve routed layouts",
    "A decision that could only tie",
    "Which inputs can be scored",
    "A second endpoint query",
    "Where the two changes come from",
    "What a read can reveal",
    "The cost of a fixed choice",
    "Do the internal pins agree",
    "From a forecast to an experiment",
    "Scope and reproduction",
]


def require(ok, label):
    if not ok:
        raise ValueError(label)


def read(name):
    return (ROOT / name).read_bytes()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def obj(n):
    return json.loads(read(REC + n + ".json"))


def rows(raw):
    return list(csv.DictReader(io.StringIO(raw.decode("ascii"))))


def number(x, places=3, show=False):
    # Use exact integers and round to nearest with ties away from zero at the displayed digit.
    n = (-1 if F(x) < 0 else 1) * int(abs(F(x)) * 10**places + F(1, 2))
    v = str(abs(n)).rjust(places + 1, "0")
    sign = "-" if n < 0 else ("+" if show and n > 0 else "")
    return sign + (v[:-places] + "." + v[-places:] if places else v)


def ps(x):
    return number(F(x) / 1000, show=True)


def math(x):
    return "$" + str(x) + "$"


def table(lines):
    return "\n".join(" & ".join(line) + r"\\" for line in lines)


def panel():
    doc = obj("crossed/results")
    require(
        doc["decision"] == "HOLD"
        and doc["physical"] is doc["approved"] is False
        and doc["forecast"] == "c54800e4c9ba64ed34e01e910ea3ae1b01d4fe22"
        and doc["unique_hashes"]
        == {"sdc_sha256": 1, "gds_sha256": 12, "net_sha256": 12, "spef_sha256": 12},
        "wrong crossed panel",
    )
    settings = [
        z
        for source in ("placement", "crossed/placement", "crossed/previous/placement")
        for z in obj(source)
    ]
    require(
        len({r["mode"] for r in settings}) == len(settings) == 12
        and Counter((r["target"], r["placement"]["initial"]) for r in settings)
        == {(76, "0.8000"): 5, (76, "0.8100"): 1, (82, "0.8200"): 6},
        "placement settings",
    )
    require(
        all(
            r["placement"]["initial"] == doc["settings"][r["mode"]]["initial"]
            for r in settings
        ),
        "placer",
    )
    center = doc["scores"]["tt"]
    gaps = center["gaps_fs_76_82"]
    panel_rows = []
    for name, tag in zip(("D broadcast", "E tagged", "E matched"), TAGS, strict=True):
        values = []
        for i in (0, 1):
            for order in ORDER:
                mark = r"^{*}" if (tag == "D") == bool(i) else ""
                values.append(math(ps(gaps[order][tag][i]) + mark))
        panel_rows.append([name, *values])
    for corner in CORNERS:
        score = doc["scores"][corner]
        for order in ORDER:
            g = score["gaps_fs_76_82"][order]
            require(g["D"][1] < -50000 and g["tagged"][1] > 50000, "control effect")
            require(
                g["tagged"][1] - g["tagged"][0] - g["D"][1] + g["D"][0]
                == score["contrasts"][order]["interaction_tag_fs"],
                "interaction",
            )
    method_names = {
        "original": "Original D76",
        "control": "Control only",
        "placement": "Shared shift",
        "midpoint": "Midpoint",
        "always_direct": "Always Direct",
        "always_neural": "Always Neural",
    }
    actions = rows(read(REC + "crossed/choices.csv"))
    keys = {(r["layout"], r["corner"], r["method"]) for r in actions}
    require(len(keys) == len(actions) == 108, "decisions")
    for x in actions:
        corner = x["corner"]
        actual = doc["scores"][corner]["held_out"][x["layout"]]
        option = x["method"]
        v = int(x["observed_gap_fs"])
        require(actual["gap_fs"] == v, "observed gap")
        naive = {"always_direct": "default", "always_neural": "neural"}
        if option in naive:
            pick = naive[option]
        else:
            pred = int(x["twice_predicted_gap_fs"])
            require(pred == actual["twice_prediction_fs"][option], "forecast")
            pick = "default" if pred <= 0 else "neural"
        cost = max(v if pick == "default" else -v, 0)
        require(
            cost == int(x["excess_fs"]) == actual["excess_fs"][option]
            and pick == x["choice"] == actual["decisions"][option],
            "decision cost",
        )
        require(
            actual["decisions"]["original"] == actual["decisions"]["midpoint"],
            "structural tie",
        )
    loss = []
    for key, name in method_names.items():
        base = [x for x in actions if x["corner"] == "tt" and x["method"] == key]
        require(len(base) == 6, "test count")
        values = [int(x["excess_fs"]) for x in base]
        error = "--"
        if not key.startswith("always"):
            e = sum(
                abs(int(x["twice_predicted_gap_fs"]) - 2 * int(x["observed_gap_fs"]))
                for x in base
            )
            error = number(F(e, 12000))
        loss.append(
            [
                name,
                error,
                str(sum(x > 0 for x in values)),
                number(F(sum(values), 6000)),
                number(F(max(values), 1000)),
            ]
        )
    return {
        "Panel": table(panel_rows),
        "Choices": table(loss),
        "InteractA": ps(center["contrasts"][ORDER[0]]["interaction_tag_fs"]),
        "InteractB": ps(center["contrasts"][ORDER[1]]["interaction_tag_fs"]),
        "Peak": ps(gaps[ORDER[0]]["matched"][1]),
    }


def endpoints():
    meta = obj("directions/review")
    doc = obj("directions/population")
    old = obj("population/summary")
    slots = zlib.decompress(read(REC + "directions/slots.csv.z"))
    require(
        doc["decision"] == meta["decision"] == "HOLD"
        and doc["physical"] is meta["physical"] is False
        and sha(slots) == meta["rows_sha256"] == doc["slots_sha256"]
        and meta["slots"] == len(slots.splitlines()) - 1 == 12288
        and len(meta["views"]) == 12
        and sha(read(REC + "directions/replies.zip")) == meta["zip_sha256"]
        and all(
            g["present"] == [256] * 4 and not any(g["mask_changes"].values())
            for g in meta["views"].values()
        ),
        "incomplete directions",
    )
    raw = read(REC + "directions/classes.csv")
    earlier = read(REC + "population/classes.csv")
    require(
        sha(raw) == doc["rows_sha256"]
        and sha(earlier) == old["rows"]
        and old["sample"] == doc["sample_sha256"]
        and sha(zlib.decompress(read(REC + "timing/endpoints.csv.z")))
        == old["endpoints"],
        "class tables",
    )
    all_rows = rows(raw)
    require(len(all_rows) == 792 and len(rows(earlier)) == 792, "class inventory")
    for m in MODES:
        for c in CORNERS:
            values = [r for r in all_rows if r["layout"] == m and r["corner"] == c]
            require(
                {(int(r["carry"]), int(r["k"])) for r in values}
                == {(a, b) for a in range(2) for b in range(33)}
                and len(values) == 66,
                "missing class",
            )
            x = doc["layouts"][m][c]
            g = x["groups"]
            require(
                g["old"] == old["layouts"][m][c]["groups"]["exact"]
                and g["exact"] == g["exact_weighted"],
                "population tie",
            )
            known = [r for r in values if r["old_gap_fs"]]
            new = [r for r in values if not r["old_gap_fs"]]
            for label, source, field in (
                ("old", known, "total"),
                ("same", known, "total"),
                ("recovered", new, "total"),
                ("exact", values, "total"),
                ("equal_classes", values, ""),
                ("exact_visible", values, "visible"),
                ("exact_joint", values, "joint"),
            ):
                w = total = cost = 0
                for r in source:
                    n = int(r[field]) if field else 1
                    v = int(r["old_gap_fs" if label == "old" else "gap_fs"])
                    w += n
                    total += v * n
                    cost += n * max(0, -v if x["unconditional_gap_fs"] > 0 else v)
                require(
                    (w, F(total, w), F(cost, w))
                    == (
                        int(g[label]["weight"]),
                        F(g[label]["mean_gap_fs"]),
                        F(g[label]["mean_excess_fs"]),
                    ),
                    label,
                )
            require(
                int(g["exact"]["weight"]) == N and int(g["sample"]["weight"]) == 4096,
                "input count",
            )
    return doc["layouts"], all_rows


def gap(g, label):
    return F(g[label]["mean_gap_fs"])


def input_tables():
    data, all_rows = endpoints()
    report = []
    write = []
    costs = []
    boundary = []
    for name, m in zip(LABELS, MODES, strict=True):
        x = data[m]["tt"]
        g = x["groups"]
        require(x["unconditional_gap_fs"] > 0, "peak winner")
        report.append(
            [
                name,
                *[math(ps(gap(g, k))) for k in ("old", "same", "recovered", "exact")],
                number(100 * F(x["strict_fraction_on_old"])),
            ]
        )
        write.append(
            [
                name,
                *[
                    math(ps(gap(g, k)))
                    for k in ("equal_classes", "exact", "exact_visible")
                ],
                *[
                    number(100 * F(int(g[k]["weight"]), N))
                    for k in ("exact_visible", "exact_joint")
                ],
            ]
        )
        costs.append(
            [
                name,
                *[
                    number(F(g[k]["mean_excess_fs"]) / 1000)
                    for k in (
                        "exact",
                        "exact_visible",
                        "sample",
                        "sample_visible",
                        "sample_weighted",
                    )
                ],
            ]
        )
        boundary.append(
            [
                name,
                math(ps(x["unconditional_gap_fs"])),
                *[math(ps(gap(data[m][c]["groups"], "exact"))) for c in CORNERS],
            ]
        )
    here = data[FOCUS]["tt"]
    g = here["groups"]
    old, same, extra, full = [gap(g, k) for k in ("old", "same", "recovered", "exact")]
    portion = F(int(g["recovered"]["weight"]), N)
    require(
        portion == F(5, 8)
        and (1 - portion) * same + portion * extra == full
        and old < 0 < same
        and extra < full < 0,
        "worked example",
    )
    focus = [r for r in all_rows if r["layout"] == FOCUS and r["corner"] == "tt"]
    added = [r for r in focus if not r["old_gap_fs"]]
    require(
        [(r["carry"], r["k"]) for r in added] == [("0", "0"), ("0", "1"), ("1", "0")],
        "missing inputs",
    )
    cells = []
    for r in added:
        cells.append(
            [
                r["carry"],
                r["k"],
                number(F(100 * int(r["total"]), N), 1) + r"\%",
                *[
                    number(F(int(r["period" + lane + "_fs"]), 10**6), 6)
                    for lane in "01"
                ],
                math(ps(int(r["gap_fs"]))),
            ]
        )
    example = next(r for r in focus if (r["carry"], r["k"]) == ("1", "2"))
    chart = []
    for label, v in (
        ("Old paths, old inputs", old),
        ("Both directions, old inputs", same),
        ("Both directions, all inputs", full),
    ):
        bar = "leftbar" if v < 0 else "rightbar"
        chart.append(
            [
                label,
                "\\" + bar + "{" + number(abs(v) * F(57, 100000), 2) + "}",
                math(ps(v)),
            ]
        )
    threshold = same / (same - extra)
    require(
        0 < threshold < portion and same * (1 - threshold) + extra * threshold == 0,
        "mix",
    )
    return {
        "Report": table(report),
        "Writes": table(write),
        "Costs": table(costs),
        "Boundary": table(boundary),
        "Cells": table(cells),
        "Chart": table(chart),
        "Old": ps(old),
        "Same": ps(same),
        "Extra": ps(extra),
        "Full": ps(full),
        "OldMag": number(abs(old) / 1000),
        "SameMag": number(abs(same) / 1000),
        "FullMag": number(abs(full) / 1000),
        "StepA": ps(same - old),
        "StepB": ps(full - same),
        "Crossing": number(100 * threshold, 2),
        "MatchedEqual": ps(gap(g, "equal_classes")),
        "MatchedVisible": ps(gap(g, "exact_visible")),
        "Strict": number(100 * F(here["strict_fraction_on_old"])),
        "ExampleOld": ps(int(example["old_gap_fs"])),
        "ExampleNew": ps(int(example["gap_fs"])),
        "CostN": number(F(g["exact"]["mean_excess_fs"]) / 1000),
        "CostD": number((F(g["exact"]["mean_excess_fs"]) + full) / 1000),
        "SampleN": ", ".join(
            data[m]["tt"]["groups"]["sample_visible"]["weight"] for m in MODES
        ),
        "FastSame": ps(gap(data[FOCUS]["ff"]["groups"], "same")),
        "SlowSame": ps(gap(data[FOCUS]["ss"]["groups"], "same")),
    }


def logic_checks():
    summary = obj("directions/logic/support")
    paths = zlib.decompress(read(REC + "directions/logic/paths.csv.z"))
    classes = zlib.decompress(read(REC + "directions/logic/classes.csv.z"))
    require(
        sha(paths) == summary["path_rows_sha256"]
        and sha(classes) == summary["class_rows_sha256"]
        and summary["plan"] == "d29bca193a086432cfb59ff7be8281481db4e5c8"
        and not summary["physical"]
        and not summary["approved"]
        and summary["decision"] == "HOLD",
        "pin screen",
    )
    samples = Counter()
    for i in range(4096):
        raw = hashlib.sha256(f"sv-visible-reference-v1/{i}".encode("ascii")).digest()
        a, q = int.from_bytes(raw[:4], "big"), int.from_bytes(raw[4:8], "big")
        k = ((a + q) ^ (a + q + 1)).bit_length() - 1
        samples[raw[8] & 1, k] += 1
    traces = rows(paths)
    groups = rows(classes)
    require(
        len(traces) == 3072 and len(groups) == 3168 and sum(samples.values()) == 4096,
        "logic denominator",
    )
    lines = []
    missing = 0
    for label, m in zip(LABELS, MODES, strict=True):
        rows_m = [r for r in traces if r["layout"] == m]
        require(
            len(rows_m) == 768
            and all(
                r["endpoint"] == r["pins"] == r["cofactor"]
                and r["stable"] in ("0", r["endpoint"])
                for r in rows_m
            ),
            "partial support",
        )
        rejected = sum(r["stable"] == "0" for r in rows_m)
        missing += rejected
        for corner in CORNERS:
            one = [
                r
                for r in groups
                if r["layout"] == m
                and r["corner"] == corner
                and r["screen"] == "stable"
            ]
            require(
                len(one) == 66
                and all(
                    r["total"] == r["rankable"]
                    and int(r["opposite"]) == 0
                    and int(r["fixed"]) in (0, int(r["total"]))
                    for r in one
                ),
                "decision after screen",
            )
            require(
                not any(
                    samples[int(r["carry"]), int(r["k"])]
                    for r in one
                    if r["fixed"] == "0"
                ),
                "sample loss",
            )
            lost = 1 - F(sum(int(r["fixed"]) for r in one), N)
            expected = summary["layouts"][m][corner]["screens"]["stable"]["all"]
            require(
                lost == 1 - F(expected["fixed_fraction"])
                and (not m.endswith("-matched") or not lost),
                "joint support",
            )
            if corner == "tt":
                fraction = (
                    "0" if not lost else f"{lost.numerator:,} / {lost.denominator:,}"
                )
        lines.append([label, str(768 - rejected), str(rejected), fraction])
    require(missing == 36, "logic exclusions")
    return {
        "Logic": table(lines),
        "PathCount": f"{len(traces):,}",
        "Excluded": str(missing),
    }


def controls():
    areas = obj("maps/proof")["comparison"]
    vals = {
        "AreaA": number(areas[ORDER[0]]["delta_percent"]),
        "AreaB": number(areas[ORDER[1]]["delta_percent"]),
    }
    shots = nbytes = 0
    for m in MODES[1::2]:
        pair = []
        for stage in ("rtl", "mapped"):
            p = BENCH + m + "/" + stage
            rec = json.loads(read(p + ".json"))
            raw = zlib.decompress(read(p + ".bin.z"))
            require(
                rec["layout"] == m
                and rec["phase"] == stage
                and rec["reply_sha256"] == sha(raw)
                and len(raw) == rec["reply_bytes"] == 108 * rec["shots"]
                and rec["decision"] == "HOLD"
                and rec["physical"] is False
                and rec["distinct_programs"] == 310,
                "functional replay",
            )
            pair.append(raw)
            nbytes += len(raw)
            shots += rec["shots"]
        require(pair[0] == pair[1], "incorrect digital receipt")
    require((nbytes, shots) == (518400, 4800), "shots")
    return {**vals, "Shots": f"{shots:,}", "Bytes": f"{nbytes:,}"}


def values():
    return {**panel(), **input_tables(), **logic_checks(), **controls()}


def generate():
    return "".join(
        "\\newcommand{\\sv" + k + "}{" + v + "}\n" for k, v in values().items()
    ).encode("ascii")
