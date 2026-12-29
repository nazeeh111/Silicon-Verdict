"""Extract the manuscript's data from the published experiment, using exact counts."""

import hashlib
import json
from fractions import Fraction as Q
from functools import lru_cache
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAYOUT = ROOT / "asic/carrytile/encoded/layout"
TIMING = LAYOUT / "analysis"
ORDERS = ROOT / "bench/carrytile/orders"
NAME = "paired-adders"
PIN = "1b1aaf870c92e76d649e983bea86c32f37c25acc"
PERIOD_PLAN = "83c4c760bdbeb5b449e6f8090731872e48a6df52"
RELEASE = "a155cde80c472387d679368862375da4f0a9216d"
BYPASS = "e2619affb465fd3cf8e08e81cf6ea09cf4df4b93"
BASE = "https://github.com/nazeeh111/Silicon-Verdict/"
LINKS = {
    BASE + "blob/" + BYPASS + "/bench/carrytile/orders/controls.md",
    BASE
    + "blob/41eb4f566b11c7f167a8ed58ed3ff33e734b7b2f/bench/carrytile/orders/control-plan.md",
    BASE + "tree/" + PIN + "/asic/carrytile/encoded/layout",
    BASE
    + "blob/690075a2f9d798cc05442f52572ef3b6ea830d46/bench/carrytile/orders/ties.md",
    BASE + "blob/" + PERIOD_PLAN + "/bench/carrytile/orders/plan.md",
    BASE + "tree/" + RELEASE + "/bench/carrytile/orders",
    BASE + "tree/" + RELEASE + "/asic/carrytile/encoded/layout",
    BASE + "blob/" + RELEASE + "/docs/downloads.md",
    "https://nazeeh111.github.io/Silicon-Verdict/orders/",
}
REFS = {
    "roy": "https://arxiv.org/abs/2205.07000v1",
    "lu": "https://arxiv.org/abs/2601.01765",
    "arnold": "https://arxiv.org/abs/2606.06530",
    "pilato": "https://arxiv.org/abs/2612.09567",
    "chhabria": "https://arxiv.org/abs/2305.06917",
    "spo": "https://arxiv.org/abs/1710.08005",
    "li": "https://doi.org/10.3390/electronics12234853",
    "fpga": "https://doi.org/10.2197/ipsjtsldm.13.39",
    "bryant": "https://www.cs.cmu.edu/~bryant/pubdir/ieeetc86.pdf",
    "trace": "https://github.com/nazeeh111/Trace-RTL-1B/blob/4b6f5437986e57ada72abc386c2e08776866a7ef/prefix/README.md",
    "opensta": "https://github.com/The-OpenROAD-Project/OpenSTA",
    "rsz": "https://openroad.readthedocs.io/en/latest/main/openroad/rsz/README.html",
    "pdk": "https://github.com/IHP-GmbH/IHP-Open-PDK",
    "yosys": "https://yosyshq.readthedocs.io/projects/yosys/en/latest/using_yosys/synthesis/cell_libs.html",
}
ANCHORS = [
    "When an Adder Test Misses the Carry Chain",
    "Two programs and six layouts",
    "What an input can reveal",
    "Predictions made before routing",
    "Error and decision cost",
    "Accounting for the gap",
    "Two windows for one input",
    "Coverage at a limited clock budget",
    "Where the coverage comes from",
    "Does the first optimum decide the result?",
    "Can the control pass at the same clock?",
    "Checking the register evidence",
    "The boundary of a layout",
    "Interpretation and limits",
    "Data and code",
]
PAGES = {
    "PhysicalRows": 2,
    "MaskRows": 3,
    "GapRows": 4,
    "CostRows": 5,
    "PartRows": 6,
    "CoverageRows": 8,
    "FloorRows": 9,
    "TieRows": 10,
    "GuardRows": 11,
    "DemoRows": 12,
    "FillRows": 13,
}
LABELS = {"carrytile": "Direct", "carryfliptile": "Neural"}
WIDTHS = (0, 8, 32)
CORNERS = {"ff": "Fast", "tt": "Typical", "ss": "Slow"}
TOTAL = 1 << 65


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def names():
    return [f"{n}-f{w}" for n, w in product(LABELS, WIDTHS)]


def inputs():
    files = [
        LAYOUT / file
        for file in (
            "forecast.json",
            "projects.json",
            "artifacts.json",
            "plan.md",
            "edge-plan.md",
            "process.md",
            "edge-check.md",
        )
    ]
    files.extend(
        TIMING / k
        for k in (
            "classes.csv",
            "results.json",
            "accounting.json",
            "controls.json",
            "limits.json",
            "views.json",
            "slots.csv.z",
            "inverted.csv.z",
            "terms.csv.z",
            "source.json",
            "replies.zip",
        )
    )
    files.extend(
        ORDERS / k
        for k in ("plan.md", "results.json", "positions.json", "replay.py", "ties.json")
    )
    files.extend(
        ORDERS / k
        for k in (
            "control-plan.md",
            "reference.json.z",
            "controls.json",
            "retiming.json",
            "controls-demo/record.json",
            "controls-demo/pins.bin.z",
        )
    )
    files.append(ROOT / "output/replication/silicon-verdict-orders.zip")
    for m in names():
        files.extend(
            (LAYOUT / f"records/{m}/delivery.json", LAYOUT / f"devices/{m}.json")
        )
        files.extend(
            ORDERS / f"demo/{m}" / k
            for k in ("record.json", "rtl.bin.z", "mapped.bin.z", "routed.bin.z")
        )
    files.append(LAYOUT / "edges/adjacent.json")
    for w in (8, 32):
        files.extend(
            LAYOUT / f"edges/{sub}carryfliptile-f{w}.json" for sub in ("", "checks/")
        )
    return {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in sorted(files)}


def identity():
    return sha(
        json.dumps(inputs(), sort_keys=True, separators=(",", ":")).encode("ascii")
    )


def fmt(value, n=3):
    units = 10**n
    v = round(Q(value) * units)
    return (
        ("-" if v < 0 else "")
        + str(abs(v) // units)
        + "."
        + str(abs(v) % units).zfill(n)
    )


def ps(fs):
    return "$" + fmt(Q(fs) / 1000) + "$"


def prob(f, n=2):
    return fmt(Q(f) * 100, n)


def weight(n):
    if n == 0:
        return "0"
    a = Q(n, TOTAL)
    require(a.numerator == 1, "not a reciprocal")
    return f"{a.denominator:,}"


def two_gaps(rows):
    """Vector marks for the three typical mean comparisons."""
    objects = []
    for j, w in enumerate(WIDTHS):
        y = 72 - 24 * j
        for i, name in enumerate(LABELS):
            gap = Q(rows[f"{name}-f{w}/tt"]["uniform"]["actual_gap_fs"]) / 1000
            x = Q(223) + gap * Q(1, 2)
            require(73 <= x <= 373, "plot scale")
            shape = r"\dmark" if i == 0 else r"\nmark"
            objects.append(r"\put(" + fmt(x, 2) + "," + str(y) + "){" + shape + "}")
        left, right = sorted(
            Q(223) + Q(rows[f"{k}-f{w}/tt"]["uniform"]["actual_gap_fs"]) / 2000
            for k in LABELS
        )
        objects.insert(
            0,
            r"\put("
            + fmt(left, 2)
            + ","
            + str(y)
            + r"){\color{soft}\rule[-0.8pt]{"
            + fmt(right - left, 2)
            + r"pt}{1.6pt}}",
        )
    return "\n".join(objects)


def check_story(ties, schedule, arc, costs, limits):
    import csv
    import io

    from asic.carrytile.encoded.layout import report

    key = "8/tt/encode"
    shared = schedule["panels"][key]["witnesses"]["common"]
    request = shared["case"]
    require(
        [request[k] for k in ("a", "q", "c", "k")] == [0, 0, 0, 0], "example operands"
    )
    require(
        shared["requests_ps"] == [43932] * 2
        and [r["periods_fs"] for r in request["orders"]]
        == [[44242725, 43844210], [44249476, 43881628]],
        "figure 2 example",
    )
    require(
        ties["outcomes"][key]["uniform"]["intervals"][0]["first_extra_fs"] == 372
        and ties["outcomes"][key]["uniform"]["max_extra_fs"] == 130372,
        "center sensitivity",
    )
    optional = schedule["panels"]["8/ff/encode"]["tolerances_fs"]["95750"]
    require(
        optional["common"]["count"] == 0
        and optional["separate"]["count"] == TOTAL // 4,
        "tolerance",
    )
    require(
        all(
            schedule["panels"][f"{w}/{t}/plain"]["tolerances_fs"]["25000"]["common"][
                "count"
            ]
            == TOTAL // 8
            for w, t in product((8, 32), CORNERS)
        ),
        "no inversion control",
    )
    rows = csv.DictReader(
        io.StringIO(report.restore(TIMING, "terms.csv.z").decode("ascii"))
    )
    terms = {
        (r["mode"], int(r["lane"])): (int(r["period_fs"]), int(r["delay_cell_fs"]))
        for r in rows
        if r["corner"] == "tt"
        and r["mode"].endswith("-f8")
        and all(r[k] == "0" for k in ("carry", "initial", "complement", "bit"))
    }
    checks = []
    for j, order in enumerate(LABELS):
        first, second = [terms[order + "-f8", l] for l in (j, 1 - j)]
        gap, delay = (a - b for a, b in zip(first, second, strict=True))
        checks.append((gap, delay, gap - delay))
    require(
        checks == [(398515, 408775, -10260), (-367848, -382595, 14747)],
        "low-bit path accounting",
    )
    require(
        max(v["max_abs_residual_fs"] for v in arc["layouts"].values()) == 25, "residual"
    )
    bounds = limits["outcomes"]["tt/uniform"]["minima"]["order_known"]
    require(
        [ps(bounds[k]) for k in ("mae_fs", "selectable_excess_fs", "whole_excess_fs")]
        == ["$157.200$", "$55.497$", "$44.023$"],
        "lower bounds",
    )
    loo = sorted(-Q(x) for x in costs["drop_one_layout_differences_fs"])
    require((ps(loo[0]), ps(loo[-1])) == ("$116.043$", "$134.004$"), "omission range")


def guard_rows():
    import zlib
    from itertools import chain

    data = read(ORDERS / "controls.json")
    shifted = read(ORDERS / "retiming.json")
    operations = read(ORDERS / "controls-demo/record.json")
    h = sha((ORDERS / "controls.json").read_bytes())
    require(
        data["plan"] == sha((ORDERS / "control-plan.md").read_bytes())
        and data["table"]
        == sha(zlib.decompress((ORDERS / "reference.json.z").read_bytes()))
        and data["population"] == TOTAL
        and data["static_fs"] == data["delivery_fs"] == 25000
        and shifted["source"] == operations["controls_sha256"] == h
        and shifted["checked"] == 180
        and all(
            x["physical"] is x["approved"] is False
            and x["decision"] == "HOLD"
            and x["measurements"] == 0
            for x in (data, shifted, operations)
        ),
        "reference check",
    )
    values = []
    lost = 0
    for w, t in product(WIDTHS, CORNERS):
        key = f"{w}/{t}/0"
        raw = data["panels"][key]
        shared, separate = raw["common"], raw["separate"]
        shift = shifted["panels"][key]["targets"]
        if w:
            require(
                shared["targets"]["original_optima"]["ticks"] == 0,
                "original clock passes control",
            )
            lost += shift["ticks"]
            require(
                all(
                    raw[k]["targets"]["mass"]
                    == data["panels"][f"{w}/{t}/1"][k]["targets"]["mass"]
                    for k in ("common", "separate")
                ),
                "minimum index",
            )
        require(
            shared["word"]["mass"] == shared["targets"]["mass"]
            and all(
                raw[k]["arithmetic"] == raw[k]["control"]
                and raw[k]["taps"]["mass"] == 0
                for k in ("common", "separate")
            ),
            "additional setup",
        )
        cells = [
            shared["arithmetic"],
            shared["targets"],
            separate["targets"],
            separate["word"],
        ]
        values.append(
            [
                str(w),
                CORNERS[t],
                *(str(Q(x["mass"], TOTAL)) for x in cells),
                str(shift["delay_ps"]),
            ]
        )
    sample = data["example"]
    example = data["panels"]["8/tt/0"]["common"]
    require(
        lost == 1992
        and max(x["control_fs"] for x in sample) == 8857264
        and max(chain.from_iterable(x["targets_fs"] for x in sample)) == 44855796
        and all(
            x[y]["taps_min"] == x[y]["taps_max"] == 4
            for x in sample
            for y in ("first", "center")
        )
        and shifted["panels"]["8/tt/0"]["targets"]["requests_ps"] == [44192, 44906]
        and example["targets"]["ticks_ps"] == [44978] * 2
        and example["word"]["ticks_ps"] == [45007] * 2
        and example["targets"]["mass"] * 128 == example["arithmetic"]["mass"]
        and all(
            example["targets"]["taps"][f"order{i}_5_5"] == example["targets"]["mass"]
            for i in (0, 1)
        ),
        "control interpretation",
    )
    totals = [0] * 4
    pins = zlib.decompress((ORDERS / "controls-demo/pins.bin.z").read_bytes())
    cursor = 0
    for mode in names():
        entry = operations["layouts"][mode]
        totals[0] += entry["trials"]
        for phase in ("rtl", "mapped", "routed"):
            step = entry["steps"][phase]
            count = step["bytes"]
            require(
                sha(pins[cursor : cursor + count]) == step["sha256"], "bypass pin bytes"
            )
            cursor += count
            totals[1] += count
            totals[2] += step["injections"]
            totals[3] += step["visible"]
    require(
        cursor == len(pins)
        and totals == [156, 117936, 624, 312]
        and operations["paired_components"] == 318
        and operations["changed_decoder_commands_among_paired_components"] == 307,
        "bypass counts",
    )
    return values


@lru_cache(maxsize=1)
def rows():
    # Load only verified headers for the process checks, with the complete
    # SPICE recount available separately in the registered workflow.
    from asic.carrytile.encoded.layout import device, edge_archive, report

    report.check(TIMING)
    result = read(TIMING / "results.json")
    costs = result["totals"]["tt/uniform"]
    arc = read(TIMING / "accounting.json")
    limits = read(TIMING / "limits.json")
    schedule = read(ORDERS / "results.json")
    later = read(ORDERS / "positions.json")
    pinset = inputs()
    require(len(pinset) == 71, "data inventory")
    ties = read(ORDERS / "ties.json")
    require(
        ties["physical"] is ties["approved"] is ties["prospective"] is False
        and ties["measurements"] == 0
        and ties["decision"] == "HOLD"
        and ties["source"]
        == {
            k: sha((ORDERS / k).read_bytes())
            for k in ("positions.json", "results.json")
        }
        and ties["static_fs"] == ties["tolerance_fs"] == 25000,
        "tie comparison",
    )
    tie_count = 0
    balanced_high = 0
    require(
        sha((ORDERS / "results.json").read_bytes()) == later["results_sha256"]
        and schedule["plan"] == sha((ORDERS / "plan.md").read_bytes())
        and schedule["population"] == TOTAL == later["population"]
        and arc["classes_sha256"] == result["classes"]
        and arc["terms_sha256"] == sha(report.restore(TIMING, "terms.csv.z"))
        and all(
            x["physical"] is x["approved"] is False and x["decision"] == "HOLD"
            for x in (result, schedule, later, arc, limits)
        ),
        "inputs",
    )
    tables = {k: [] for k in PAGES}
    tables["GuardRows"] = guard_rows()
    gains = []
    totals = [0, 0, 0, 0]
    for order, w in product(LABELS, WIDTHS):
        m = f"{order}-f{w}"
        label = LABELS[order]
        layout = read(LAYOUT / f"records/{m}/delivery.json")
        proof = layout["proof"]
        require(
            layout["physical"] is layout["approved"] is False
            and layout["clock_ps"] == 125000
            and layout["uncertainty_ps"] == 250
            and proof["next_bits"] == 142
            and proof["outputs"] == 24
            and proof["free_bits"] == 161
            and len(proof["counterexamples"]) == 10
            and len(layout["prechecks"]) == 10,
            "routed verification",
        )
        counts = layout["counts"]
        tables["PhysicalRows"].append(
            [
                label,
                str(w),
                str(counts["design__instance__count__stdcell"]),
                fmt(Q(str(counts["design__instance__area__stdcell"])), 1),
                str(layout["signal_route_um"]),
                fmt(Q(str(layout["setup_slack_ns"]))),
                fmt(Q(str(layout["hold_slack_ns"])), 4),
            ]
        )
        key = m + "/tt"
        entry = result["layouts"][key]
        pop = entry["uniform"]
        tables["GapRows"].append(
            [
                label,
                str(w),
                ps(pop["actual_gap_fs"]),
                ps(entry["peak_gap_fs"]),
                prob(pop["reversed"]),
                prob(pop["strict_reversed"]),
                prob(pop["target_changed"]),
            ]
        )
        parts = arc["layouts"][key]
        require(
            sum(Q(x) for x in parts["parts_fs"].values()) == Q(pop["actual_gap_fs"]),
            "summed path gap",
        )
        tables["PartRows"].append(
            [
                label,
                str(w),
                ps(pop["actual_gap_fs"]),
                ps(parts["parts_fs"]["delay_cell"]),
                ps(parts["fixed_endpoint_gap_fs"]),
                ps(parts["reselected_gap_fs"]),
                prob(parts["endpoint_moved_mass"]),
            ]
        )
        first, sel = device.headers(m)
        f = sel["copy"]["layers"]["M2"]
        margin = f["total_nm2"] - 10_961_425_440
        n = first["layouts"]["filler"]["drc"]["markers"]
        final = margin
        edge = 420
        selected = first["numeric"]["filler"]
        if n:
            require(m in edge_archive.JOBS and n == 1, "wrong failure")
            rec = read(LAYOUT / f"edges/{m}.json")["selected"]
            edge = rec["edge_nm"]
            final = rec["total_nm2"] - 10_961_425_440
            again = edge_archive.headers(m)
            require(again["filler-checks"]["drc"]["markers"] == 0, "remaining marker")
            selected = again["networks"]["numeric"]["filler"]
        require(final >= 0 and n == int(margin < 0), "selected area")
        tables["FillRows"].append(
            [
                label,
                str(w),
                "$" + fmt(Q(margin, 10**6)) + "$",
                str(n),
                str(edge),
                fmt(Q(final, 10**6)),
                fmt(Q(selected["sum_fF"]), 2),
            ]
        )
        meta = read(ORDERS / f"demo/{m}/record.json")
        require(
            meta["measurements"] == 0
            and meta["responses"]["mapped"] == meta["responses"]["routed"],
            "pin record",
        )
        totals[0] += meta["unique"]
        for phase in meta["responses"].values():
            for j, k in enumerate(("uncompressed", "injected", "visible"), 1):
                totals[j] += phase[k]
    require(totals == [312, 235872, 1248, 624], "pin totals")
    for w in WIDTHS:
        z = [read(ORDERS / f"demo/{o}-f{w}/record.json") for o in LABELS]
        n = sum(x["unique"] for x in z)
        tiers = [x["responses"][k] for x in z for k in x["responses"]]
        tables["DemoRows"].append(
            [
                str(w),
                str(n),
                str(n * 20),
                str(sum(x["uncompressed"] for x in tiers)),
                str(sum(x["injected"] for x in tiers)),
                str(sum(x["visible"] for x in tiers)),
            ]
        )
        cases = result["coverage"][f"{w}/tt"]
        tables["MaskRows"].append(
            [
                str(w),
                *(
                    prob(cases[k]["fraction"][-1], 4)
                    for k in ("none", "fitted", "low7", "low8")
                ),
            ]
        )
    for key, title in (
        ("matched", "Matched"),
        ("same", "Same order"),
        ("pool", "Pooled"),
        ("calibrated", "Calibrated"),
        ("always_direct", "Direct"),
        ("always_neural", "Neural"),
    ):
        cost = costs["rules"][key]
        tables["CostRows"].append(
            [
                title,
                ps(cost["mae_fs"]) if "mae_fs" in cost else "--",
                prob(cost["wrong_mass"]),
                ps(cost["selectable_excess_fs"]),
                ps(cost["whole_excess_fs"]),
            ]
        )
    for w, t in product(WIDTHS, CORNERS):
        key = f"{w}/{t}/encode"
        observed = schedule["panels"][key]
        r = observed["counts"]
        trial = observed["tolerances_fs"]["25000"]
        tables["CoverageRows"].append(
            [
                str(w),
                CORNERS[t],
                *(
                    prob(Q(x, TOTAL), 3)
                    for x in (
                        r["reversals"],
                        r["strict_visible"],
                        trial["eligible"],
                        trial["common"]["count"],
                        trial["separate"]["count"],
                    )
                ),
            ]
        )
        tick = ties["outcomes"][key]
        u, b = tick["uniform"], tick["balanced"]
        require(
            u["maximum"] == trial["common"]["count"]
            and u["intervals"][0]["first_ps"] == trial["common"]["requests_ps"][0],
            "tie and primary optima",
        )
        if w:
            tie_count += u["ticks"]
            balanced_high += int(b["nonzero_length_ticks"] > 0)
            require(
                u["nonzero_length_ticks"] == u["higher_target_ticks"] == 0,
                "unexpected carry",
            )
        tables["TieRows"].append(
            [
                str(w),
                CORNERS[t],
                str(u["ticks"]),
                str(u["nonzero_length_ticks"]),
                str(u["center_ps"]),
                fmt(Q(u["max_extra_fs"], 1000)),
                str(b["ticks"]),
                str(b["nonzero_length_ticks"]),
            ]
        )
        vals = later["observed"][key]
        require(
            vals["0"]["common"]["whole_count"] == trial["common"]["count"],
            "clock choice",
        )
        if w:
            require(
                vals["0"]["common"]["by_minimum"] == {"0": TOTAL // 4},
                "low-bit optimum",
            )
        else:
            require(trial["common"]["count"] > 0, "zero-width empty")
        if t == "tt":
            for j in (0, 1, 4, 8):
                count = vals[str(j)]["common"]["whole_count"]
                require(count > 0 and count <= TOTAL // (2**j), "support bound")
                tables["FloorRows"].append(
                    [
                        str(w),
                        str(j),
                        weight(count),
                        weight(count * (2**j)),
                        str(vals[str(j)]["common"]["requests_ps"][0]),
                    ]
                )
    require(tie_count == 1992 and balanced_high == 5, "tie support")
    check_story(ties, schedule, arc, costs, limits)
    for v in arc["layouts"].values():
        gains.append(
            [
                Q(v[k])
                for k in ("mean_gap_fs", "fixed_endpoint_gap_fs", "reselected_gap_fs")
            ]
        )
    require(
        sum(a * b < 0 and a * c < 0 for a, b, c in gains) == 9, "delay-cell sensitivity"
    )
    return tables, {
        "OrderPlot": two_gaps(result["layouts"]),
        "RecordID": identity()[:16],
    }


def generate():
    tables, values = rows()
    vals = dict(values)
    for name, table in tables.items():
        vals[name] = "\n" + "\n".join(" & ".join(row) + r"\\" for row in table)
    return "".join(
        "\\newcommand{\\" + key + "}{" + value + "}\n" for key, value in vals.items()
    ).encode("ascii")
