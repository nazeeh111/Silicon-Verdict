"""Generate the retained-bit comparison and the two D-pin traces from pinned data."""

import argparse
import csv
import hashlib
import json
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
GATE = "bench/carrytile/targets/"
SIM = "characterization/transient/preload_exchange/"


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def data(path, sha):
    buf = (ROOT / path).read_bytes()
    check(hashlib.sha256(buf).hexdigest() == sha, "changed paper input " + path)
    return json.loads(
        buf.removeprefix(b"globalThis.SV_SIGNALS = ")
        .removeprefix(b"globalThis.SV_CELLS = ")
        .removesuffix(b";\n")
    )


def figure():
    records = data(
        "docs/bit-lab/signals.js",
        "fd6cbf3355c8a6b082d7385df64d71221d6888d7c0ca1d85534318a94d35c542",
    )
    (model,) = [
        r for r in records if (r["mode"], r["corner"]) == ("carryfliptile", "tt")
    ]
    check(
        model["volts"] == 1.2
        and model["physical"] is False
        and model["cases"]["31"]["fixed"] == [61, 31],
        "comparison changed",
    )
    lines = [
        r"\begingroup\setlength{\unitlength}{1pt}\footnotesize",
        r"\begin{picture}(454,172)",
    ]

    def put(x, y, content):
        lines.append(rf"\put({x:.2f},{y:.2f})" + "{" + content + "}")

    def label(x, y, content):
        put(x, y, r"\makebox(0,0){" + content + "}")

    def segment(p, q):
        (x, y), (u, v) = p, q
        lines.append(
            rf"\qbezier({x:.3f},{y:.3f})({(x + u) / 2:.3f},{(y + v) / 2:.3f})({u:.3f},{v:.3f})"
        )

    def plot(bit, left, low, title):
        def px(t):
            return left + (t / 1000 - low) * 182 / 24

        def py(y):
            return 41 + (y - 300000) * 94 / 600000

        label(left + 91, 161, r"\textbf{" + title + "}")
        for value in (300000, 450000, 600000, 750000, 900000):
            color = "black!60" if value == 600000 else "rulegray!58"
            put(
                left,
                py(value),
                r"\color{" + color + r"}\linethickness{0.35pt}\line(1,0){182}",
            )
            label(left - 14, py(value), f"{value / 1e6:.2f}")
        for tick in range(low, low + 25, 8):
            put(
                px(1000 * tick),
                41,
                r"\color{rulegray!80}\linethickness{0.35pt}\line(0,1){94}",
            )
            label(px(1000 * tick), 32, str(tick))
        changes = []
        for policy, color in (("original", "navy"), ("applied", "rust")):
            record = model["series"][f"31/{bit}/{policy}"]
            samples = [
                (t, v)
                for t, v in record["samples"]
                if low * 1000 <= t <= (low + 24) * 1000
            ]
            check(
                len(samples) == 13
                and all(t - u == 2000 for (u, _), (t, _) in pairwise(samples))
                and all(300000 <= y <= 900000 for _, y in samples),
                "figure sampling",
            )
            ((a, b),) = [
                (a, b)
                for a, b in pairwise(samples)
                if (a[1] < 600000) != (b[1] < 600000)
            ]
            check(
                [a[0], b[0]] == record["bracket"]
                and abs(a[0] + (600000 - a[1]) * 2000 / (b[1] - a[1]) - record["delay"])
                < 1.5,
                "plotted crossing",
            )
            check(record["bit"] == bit, "wrong plotted destination")
            changes.append(record["delay"])
            xy = [(px(t), py(y)) for t, y in samples]
            lines.append(r"{\color{" + color + r"}\linethickness{0.7pt}")
            for lft, rgt in pairwise(xy):
                segment(lft, rgt)
            for x, y in xy:
                if policy == "original":
                    put(x, y, r"\makebox(0,0){\rotatebox{45}{\rule{4pt}{4pt}}}")
                else:
                    put(x - 1.25, y - 1.25, r"\rule{2.5pt}{2.5pt}")
            lines.append("}")
        delta = changes[1] - changes[0]
        label(left + 91, 147, "Shift $" + f"{delta / 1000:.3f}" + r"\ps$")
        return delta

    check(
        (
            plot(29, 29, 5684, "Neural bit 29, additional"),
            plot(31, 260, 5940, "Neural bit 31, nominated"),
        )
        == (-8899, -249),
        "plotted shifts",
    )
    label(227, 18, "Time from branch midpoint (ps)")
    put(95, 4, r"\color{navy}\makebox(0,0){\rotatebox{45}{\rule{4pt}{4pt}}}")
    put(102, 4, r"\makebox(0,0)[l]{Original preload}")
    put(198, 2.5, r"\color{rust}\rule{3pt}{3pt}")
    put(206, 4, r"\makebox(0,0)[l]{Modular preload}")
    label(338, 4, "D voltage in volts")
    return "\n".join([*lines, r"\end{picture}", r"\endgroup", ""])


def values():
    find = data(
        GATE + "findings.json",
        "48a1ca96e9f6d8ca5147257f0948c46340fe1726dd881cd96664c861eda75f99",
    )
    logs = data(
        GATE + "records/report.json",
        "6ce68061a86a6cf3a83070e12d4d1814ab2a35db1d9cb438c1b812565d1a1c73",
    )
    waves = data(
        SIM + "outcomes.json",
        "8ae968b439b35cbcf0ce00004f66db9811df16b2f4e19d2ed8e3300f08d17903",
    )
    check(
        all(
            d["physical"] is d["approved"] is False and d["decision"] == "HOLD"
            for d in (find, logs, waves)
        ),
        "evidence type",
    )
    check(logs["inputs"] == find["inputs"], "mismatched test words")
    macros = {}
    table = []
    for label, key in (
        ("Original", "original"),
        ("Byte distance", "coupled"),
        ("Ordinary exchanges", "strict_protected"),
        ("Modular exchanges", "applied"),
        ("Modular, no floors", "modular_0"),
    ):
        d = find["rules"][key]
        check(
            (
                d["settings"],
                d["union_bits"],
                d["eligible_lanes"],
                d["unavailable_lanes"],
            )
            == (198, 720, 6885, 243),
            "incorrect coverage",
        )
        tests = logs["injections"].get(key)
        if tests is not None:
            check(
                tests["injections"] == 12 * d["union_bits"]
                and tests["detected"] == 12 * d["exposed_bits"]
                and tests["all_exposed"] == d["all_lane_bits_exposed"],
                "scan mismatch",
            )
        row = [
            label,
            *[
                f"{d[n]:,}"
                for n in ("exposed_bits", "all_union_exposed", "all_lane_bits_exposed")
            ],
            f"{tests['detected']:,}" if tests else "--",
        ]
        table.append(" & ".join(row) + r" \\")
    macros["visibilityRows"] = "\n".join(table)
    pins = logs["pins"]
    check(
        not (
            pins["direction_differences"]
            or pins["side_stability_differences"]
            or pins["steady_differences"]
        ),
        "classification changed",
    )
    macros["pinChanges"] = f"{pins['pin_changes']:,}"
    macros["pinChecks"] = f"{pins['paired_checks']:,}"
    readings = [o for c in waves["sources"].values() for o in c.values()]
    n, samples, fallback, multi = [
        sum(t[k] for t in readings) for k in ("traces", "rows", "fallback", "multi")
    ]
    check((n, samples, fallback, multi) == (72, 469056, 39, 0), "waveform census")
    macros["waveSamples"] = f"{samples:,}"
    macros["solverFallbacks"] = fallback
    rows = []
    for c, label in (("tt", "Typical"), ("ff", "Fast"), ("ss", "Slow")):
        columns = [label]
        for key in ("coupled_minus_original", "applied_minus_original"):
            result = waves["endpoint_changes"][c][key]
            nominated = result["selected"]
            check(nominated["outcome"] == {"within_band": 8}, "nominated shifts")
            u, v = nominated["delta_fs"]
            columns.extend([f"$[{u},{v}]$", str(nominated["max_expanded_fs"])])
        all_bits = result["all_six"]
        check(
            all_bits["outcome"] == {"within_band": 22, "outside_band": 2},
            "additional changes",
        )
        columns.append("$" + f"{all_bits['delta_fs'][0]:,}".replace(",", r"{,}") + "$")
        rows.append(" & ".join(columns) + r" \\")
    compare = []
    for c, title in (("tt", "Typ."), ("ff", "Fast"), ("ss", "Slow")):
        for mode, layout in (("carrytile", "First"), ("carryfliptile", "Swapped")):
            for k in (31, 32):
                d = waves["endpoint_selection"][f"{mode}-{c}-{k}"]
                check(
                    d["policies"] == ["original", "coupled", "applied"],
                    "table ordering",
                )

                def names(pins):
                    return f"{pins[0] % 32}/{pins[1] % 32}"

                fixed = d["gaps_fs"]["fixed"]
                figures = [
                    fixed[0],
                    fixed[2],
                    d["gaps_fs"]["corner"][2],
                    d["static_fs"],
                ]
                row = [title, layout, str(k), names(d["fixed"]), names(d["corner"])]
                row.extend("$" + f"{v / 1000:+.3f}" + "$" for v in figures)
                compare.append(" & ".join(row) + r" \\")
        if c != "ss":
            compare.append(r"\midrule")
    macros["selectionRows"] = "\n".join(compare)

    macros["delayRows"] = "\n".join(rows)
    pair = waves["endpoint_selection"]["carryfliptile-ss-31"]
    check(
        pair["fixed_intervals_fs"][-1] == [-2000, 2000]
        and pair["fixed"] == [61, 31]
        and pair["corner"] == [61, 30],
        "near tie",
    )
    for key in ("fixed", "corner"):
        macros[key + "Gap"] = f"{pair['gaps_fs'][key][-1] / 1000:+.3f}"
    return "".join(
        "\\newcommand{\\" + k + "}{" + str(v) + "}\n" for k, v in macros.items()
    )


def cell_replay():
    """Reconstruct the controlled example and the paired error estimates."""
    root = SIM + "side_input/"
    scores = data(
        root + "scores.json",
        "a29855a20ed390048e19193a666526f78b67d62fce67c8b24754c25de4398873",
    )
    path = root + "receiver/"
    timing = data(
        path + "timing.json",
        "df7bd73bba2de76c6f06267615840a3e27f8b1de36fc76d00634ef0f26977802",
    )
    code = "24b4f5ef64a9a16374fb26e277b7bdd99873e5e3715e61170d0f995b7f54f05a"
    results = data(path + "effects.json", code)
    window = data(
        "docs/bit-lab/cell-data.js",
        "92c7bc1abee408aa37c532154e9f9845dd2b449d70ab548ab08ed9d3fb062512",
    )
    check(
        window["results"] == code
        and window["source"] == timing["receipt"]["pin"]["commit"]
        and all(
            r["physical"] is False and r["decision"] == "HOLD"
            for r in (scores, window, results, timing)
        ),
        "NOR evidence",
    )
    blocks = scores["groups"]
    check(
        sum(b["rows"] for b in blocks.values()) == 246584
        and len(blocks) == 5
        and sum(b["fallback"] for b in blocks.values()) == 28,
        "conditional table",
    )
    check(
        len(timing["observations"]) == 120
        and sum(r["rows"] for r in timing["observations"].values()) == 696368,
        "receiver count",
    )
    parts = []
    for group in ("natural", "clamp"):
        for label in ("byte", "modular"):
            item = blocks[group]["cases"][label]
            check(
                {k: v["decision"] for k, v in item["tests"].items()}
                == {"B1": "pass", "29": "pass", "B1_Y": "miss"},
                "first-stage forecast",
            )
            fields = {k: a["shift_fs"] for k, a in item["changes"]["fine"].items()}
            check(
                sum(fields[k] for k in ("B1", "B1_Y", "wire_Y", "nor", "wire_D"))
                == fields["29"],
                "segment addition",
            )
            parts.append(fields)
    for key in ("typical", "fast", "slow"):
        for r in blocks[key]["cases"].values():
            check(r["tests"]["29"]["decision"] == "pass", "held-out input sign")
    case = "clamp-byte"
    example = window["cases"][case]
    rows = results["pairs"]
    check(
        len(rows) == 10
        and sorted(rows) == results["common"]
        and results["decision_rule"]["winner"] == "replay",
        "different comparison",
    )
    for grid in ("one", "half"):
        for key in ("zero", "liberty", "ramps", "replay"):
            errors = []
            for r in rows.values():
                pred = r[grid]["predictions"][key]
                err = Fraction(pred["estimate_fs"]) - Fraction(r["target_fs"])
                check(abs(err) == Fraction(pred["absolute_fs"]), "prediction errors")
                errors.append(abs(err))
            check(
                Fraction(results["summary"][grid]["mae_fs"][key])
                == sum(errors) / len(errors),
                "receiver errors",
            )
    macros = {}

    def ps(t):
        return f"{float(Fraction(t)) / 1000:.3f}"

    def interval(key):
        return Fraction(timing["intervals"][f"shape-{case}-{key}-half"]["interval_fs"])

    for bits in ("00", "10"):
        arm = example["runs"][bits]
        check(
            arm["delay"] == round(interval(bits))
            and len(arm["input"]) == 49
            and len(arm["output"]) == 41,
            "displayed arm",
        )
        check(
            timing["observations"][f"shape-{case}-{bits}-half"]["slew_fs"]
            == example["slew"][0],
            "different transition time",
        )
    macros["cellSlew"] = ps(example["slew"][0])
    macros["cellLow"] = ps(interval("00"))
    macros["cellHigh"] = ps(interval("10"))
    macros["cellGap"] = ps(interval("10") - interval("00"))
    macros["firstGate"] = ps(-parts[2]["B1_Y"])
    macros["nextGate"] = ps(-parts[2]["nor"])
    for key, field in (("dPin", "29"), ("firstPin", "B1_Y")):
        vals = [-r[field] for r in parts]
        macros[key + "Min"] = ps(min(vals))
        macros[key + "Max"] = ps(max(vals))
    for k, err in results["summary"]["half"]["mae_fs"].items():
        macros[k + "MAE"] = f"{float(Fraction(err)) / 1000:.4f}"
    check(
        Fraction(results["decision_rule"]["mae_advantage_fs"])
        > Fraction(results["decision_rule"]["allowance_fs"]),
        "advantage",
    )
    table = "".join("\\newcommand{\\" + k + "}{" + v + "}\n" for k, v in macros.items())

    lines = [
        r"\begingroup\setlength{\unitlength}{1pt}\footnotesize",
        r"\begin{picture}(454,163)",
    ]

    def label(x, y, content):
        lines.append(
            rf"\put({x:.2f},{y:.2f})" + "{" + r"\makebox(0,0){" + content + "}}"
        )

    def mark(x, y, i):
        if i == 0:
            lines.append(
                rf"\put({x:.2f},{y:.2f})"
                + r"{\makebox(0,0){\rotatebox{45}{\rule{3.6pt}{3.6pt}}}}"
            )
        else:
            lines.append(
                rf"\put({x - 1.6:.2f},{y - 1.6:.2f})" + r"{\rule{3.2pt}{3.2pt}}"
            )

    def panel(pin, offset, heading, ticks, ylo, yhi, levels):
        def x(t):
            return offset + 183 * (t - ticks[0]) / (ticks[-1] - ticks[0])

        def y(v):
            return 40 + 99 * (v - ylo) / (yhi - ylo)

        label(offset + 91, 154, r"\textbf{" + heading + "}")
        for level in levels:
            color = "black!52" if level == 50 else "rulegray!60"
            lines.append(
                rf"\put({offset},{y(level):.2f})"
                + "{"
                + rf"\color{{{color}}}\linethickness{{0.35pt}}\line(1,0){{183}}"
                + "}"
            )
            label(offset - 14, y(level), str(level) + r"\%")
        for t in ticks:
            lines.append(
                rf"\put({x(t):.2f},40)"
                + r"{\color{rulegray!75}\linethickness{0.35pt}\line(0,1){99}}"
            )
            label(x(t), 31, "$" + str(t) + "$")
        for i, (key, color) in enumerate([("00", "navy"), ("10", "rust")]):
            pts = example["runs"][key][pin]
            xy = [(x(t / 1000), y(q / 1000)) for t, q in pts]
            check(
                all(offset <= u <= offset + 183 and 40 <= v <= 139 for u, v in xy),
                "plot limits",
            )
            lines.append(r"{\color{" + color + r"}\linethickness{0.8pt}")
            for (u, v), (a, b) in pairwise(xy):
                lines.append(
                    rf"\qbezier({u:.3f},{v:.3f})({(u + a) / 2:.3f},{(v + b) / 2:.3f})({a:.3f},{b:.3f})"
                )
            for u, v in xy[i * 2 :: 4]:
                mark(u, v, i)
            lines.append("}")

    panel(
        "input",
        31,
        "Falling input, matched duration",
        [-140, -70, 0, 70, 140],
        -5,
        107,
        [0, 20, 50, 80, 100],
    )
    panel(
        "output",
        262,
        "Rising output, enlarged",
        [60, 70, 80, 90, 100],
        25,
        75,
        [30, 40, 50, 60, 70],
    )
    label(231, 17, "Time from input midpoint (ps)")
    for i, (left, word, col) in enumerate(
        [(109, "Low $A_1$ shape", "navy"), (239, "High $A_1$ shape", "rust")]
    ):
        lines.append(r"{\color{" + col + "}")
        mark(left, 4, i)
        label(left + 40, 4, word)
        lines.append("}")
    lines.extend([r"\end{picture}", r"\endgroup"])
    return table, "\\newcommand{\\receiverPlot}{%\n" + "\n".join(
        line + "%" for line in lines
    ) + "\n}\n"


def load_study():
    """Calculate the reported gaps directly from the 36 portable endpoint rows."""
    base = SIM + "resolution/"
    doc = data(
        base + "results.json",
        "737e51994ce7fdd567d37adccaaf03282b49555c36ef82ab47a61cb39f63bb10",
    )
    body = (ROOT / (base + "intervals.csv")).read_bytes()
    check(
        hashlib.sha256(body).hexdigest()
        == "b90bccb31717ecbc205f8a904d469e035832315c5d7e566ba5f3222d667f2621",
        "boundary intervals",
    )
    rows = list(csv.DictReader(body.decode("ascii").splitlines()))
    by = {(r["load"], r["step_ps"], int(r["physical_bit"])): r for r in rows}
    check(
        len(by) == len(rows) == 36
        and not doc["physical"]
        and doc["decision"] == "HOLD",
        "branch frame",
    )
    blocks = []
    changes = []
    for load in ("light", "nominal", "heavy"):
        group = doc["load_groups"][load]
        line = [group["scale"] if load != "nominal" else "1.0"]
        for policy, field in (("original", "original"), ("applied", "modular")):
            for pair, index in (("fixed", 31), ("slow", 30)):
                points = []
                for step in ("1", "0.5"):
                    x, y = by[load, step, 61], by[load, step, index]
                    points.append(int(x[field + "_fs"]) - int(y[field + "_fs"]))
                lo = int(x[field + "_lo_fs"]) - int(y[field + "_hi_fs"])
                hi = int(x[field + "_hi_fs"]) - int(y[field + "_lo_fs"])
                gap = points[1]
                delta = abs(gap - points[0])
                changes.append(delta)
                entry = group["contrasts"][pair][policy]
                check(
                    entry["half"]["bracket_fs"] == [lo, hi]
                    and entry["one"]["gap_fs"] == points[0]
                    and entry["half"]["gap_fs"] == gap
                    and lo * hi > 0
                    and gap * points[0] > 0
                    and entry["one"]["single"]
                    and entry["half"]["single"]
                    and abs(gap) > 2 * delta + 5
                    and entry["rule"]["sign"] * gap > 0,
                    "load contrast",
                )
                line.append(f"${gap / 1000:+.3f}$")
                if policy == "applied" and pair == "fixed":
                    bounds = f"$[{lo / 1000:g}, {hi / 1000:g}]$"
                    if load == "nominal":
                        point = f"{gap / 1000:.3f}"
        line.append(bounds)
        blocks.append(" & ".join(line) + r"\\")
    check((min(changes), max(changes)) == (7, 10), "grid changes")
    return (
        r"\newcommand{\refinedGap}{"
        + point
        + "}\n"
        + r"\newcommand{\boundaryRows}{%"
        + "\n"
        + "%\n".join(blocks)
        + "%\n}\n"
    )


def products():
    cell, plot = cell_replay()
    return {
        "visibility.tex": values() + cell + plot + load_study(),
        "samples.tex": figure(),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--out", type=Path, default=HERE)
    args = cli.parse_args()
    for filename, source in products().items():
        path = args.out / filename
        if args.record:
            path.write_bytes(source.encode("ascii"))
        check(path.read_bytes() == source.encode("ascii"), "different figure or table")
        print(filename, len(source))
