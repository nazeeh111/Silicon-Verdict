"""Check the quantitative tables against the retained JSON, including the extracted TeX archive."""

import argparse
import json
import re
import tarfile
from collections import Counter
from fractions import Fraction
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent


def data(f):
    return json.loads((ROOT / f).read_bytes())


def check(v, why):
    if not v:
        raise ValueError(why)


def ps(fs):
    return f"{fs / 1000:,.3f}"


def percent(x):
    return f"{float(x):.3f}\\%"


class Tables:
    def __init__(self, full=False):
        self.keys = set()
        self.raw = {}
        self.count = Counter()
        with tarfile.open(
            BASE / "report/silicon-verdict-report-source.tar.gz", "r:gz"
        ) as bundle:
            for f in bundle:
                if f.isfile() and re.fullmatch("[a-z0-9-]+[.]tex", f.name):
                    body = bundle.extractfile(f).read()
                    if full:
                        check(
                            body
                            == (
                                (BASE / "report" if f.name == "main.tex" else BASE)
                                / f.name
                            ).read_bytes(),
                            "stale source " + f.name,
                        )
                    self.raw[f.name[:-4]] = body.decode()

    def row(self, file, left, *values):
        prefix = left + " & "
        match = [z for z in self.raw[file].splitlines() if z.startswith(prefix)]
        check(len(match) == 1, "nonunique row " + file + " " + left)
        actual = match[0].removesuffix(r"\\").split(" & ")[len(left.split(" & ")) :]
        clean = [re.sub(r"\\textbf\{(.*)\}", r"\1", x) for x in actual]
        wanted = list(map(str, values))
        check(clean == wanted, f"{file} {left}: {clean} expected {wanted}")
        self.count[file] += len(clean)

    def phrase(self, file, phrase):
        check(phrase in self.raw[file], "missing claim in " + file + " " + phrase)
        self.keys.add((file, phrase))

    def selection(self):
        stats = data("benchmark/split/records/result.json")["scores"]
        check(stats["n"] == stats["complete"] == 88, "split cohort")
        for label, k, budget in [
            ("Signed", "signed", 1),
            ("Split", "split", 1),
            ("Signed and Joint", "pair_conventional", 2),
            ("Signed and Analytic", "pair_analytic", 2),
            ("Signed and Learned with fallback", "pair_learned", 2),
            ("Signed and Split", "pair_split", 2),
            ("Split and fitted partner", "pair_adaptive", 2),
            ("All labels", "mapped_fs", 9),
        ]:
            opt = stats["policies"][k]
            self.row(
                "split-test",
                label,
                budget,
                percent(opt["mean_regret_pct"]),
                percent(opt["worst_pct"]),
                opt["ideal_flags"],
            )
        comp = stats["contrasts"]["split_minus_learned"]
        self.phrase(
            "split-test",
            f"{comp['wins']} tasks, increased it on {comp['losses']} and tied on {comp['ties']}",
        )
        self.phrase("split-test", f"${comp['full_delta_pp']:.3f}$ percentage points")
        recovered = data("benchmark/representation/records/recovered/results.json")
        check(recovered["diagnostic_only"] is True, "promoted recovery")
        selected = recovered["cohorts"]["sample"]["tt"]["included"]
        details = data("benchmark/representation/records/recovered/task-results.json")[
            "qualified"
        ]
        rep = recovered["cohorts"]["sample"]["tt"]["cohort"]
        check(rep["n"] == 24 and rep["paired"]["changed_label"] == 0, "wrong sample")
        for name, key in [
            ("Ideal or corrected", "ideal"),
            ("Median FPGA route", "fpga"),
            ("Mapped depth", "depth"),
            ("Unit-delay simulation", "ticks"),
            ("Signed alone", "signed"),
            ("Fold alone", "fold"),
        ]:
            a = rep["strategies"][key]
            losses = []
            for task in selected:
                source = details[task]["tt"]
                costs = source["cost_fs"]
                choice = key if key in costs else source["policies"][key]["pick"]
                best = min(costs.values())
                losses.append(Fraction(100 * (costs[choice] - best), best))
            check(
                len(losses) == 24
                and sum(losses) / len(losses) == Fraction(a["mean"])
                and max(losses) == Fraction(a["max"])
                and losses.count(0) == a["attains_minimum"],
                "period recount " + name,
            )

            self.row(
                "representation",
                name,
                percent(Fraction(a["mean"])),
                percent(Fraction(a["max"])),
                a["attains_minimum"],
            )

    def one(self):
        panel = data("asic/fourway/records/outcome.json")
        for c, name in [("ff", "Fast"), ("tt", "Typical"), ("ss", "Slow")]:
            for m in ("four", "exchange4"):
                v = panel["layouts"][m]["static"][c]
                costs = [
                    max(v["lanes_fs"][str(j)] for j in v["groups"][s])
                    for s in ("direct", "signed", "binary", "skew")
                ]
                label = name + " & Original" if m == "four" else "& Exchange"
                delta = costs[2] - min(costs)
                if m == "four":
                    self.row("fourway", label, *map(ps, costs), ps(delta))
                else:
                    self.phrase(
                        "fourway",
                        "& Exchange & "
                        + " & ".join(ps(k) for k in costs[:2])
                        + " & \\textbf{"
                        + ps(costs[2])
                        + "} & "
                        + ps(costs[3])
                        + r" & 0\\",
                    )
                    check(delta == 0, "different winner")
        choices = data("asic/fourway/records/queries/summary.json")
        check(
            choices["summary"]["trials"] == 818 and choices["summary"]["words"] == 626,
            "stimulus",
        )
        for key, pair in choices["results"]["all"].items():
            for f, s in (pair["methods"], pair["methods"][::-1]):

                def count(group, method=f, pair=pair):
                    return pair["screen"][group]["50000"].get(method, 0)

                label = f.title() + " before " + s.title()
                self.phrase(
                    "fourway",
                    f"{label} & {count('local_fs')} & {count('interval_fs')} & ",
                )
                check(count("strict_fs") == 0, "unexpected clearance")
        report = data("characterization/aliases/records/findings.json")
        series = data("characterization/aliases/records/index.json")
        for key, period in zip("abcd", (1250, 1532, 1782, 5000), strict=True):
            v = report["conditions"][key]
            self.row(
                "fourway",
                f"{period:,}",
                f"{v['qualified']}/6",
                f"{v['bit_correct']}/{v['bit_known']}",
                f"{v['bytes_correct']}/{v['bytes_known']}",
                v["qualified"] * 8 - v["bytes_known"],
            )
        for trial, a, sequence in (
            ("short", 61, (0, 1, 26)),
            ("original", 205, (2, 3, 28)),
            ("full", 77, (114, 115, 140)),
        ):
            r = [z[trial + "-b"] for z in series.values()]
            check(
                all(x["expected"]["bytes"] == [sequence[-1]] * 8 for x in r),
                "expected bytes",
            )
            n = sum(x["verdict"]["bytes"].count(True) for x in r)
            seq = r"\to".join(map(str, sequence))
            self.phrase("fourway", f"{a} & ${seq}$ & 16/16 & {n}/16 &")
        check(report["conditions"]["b"]["matches"] == 48, "different bit forecast")
        self.phrase(
            "main",
            f"Only {report['conditions']['b']['bytes_correct']} full bytes are correct",
        )
        for key in ("idle", "direct", "signed", "binary", "skew", "all"):
            values = []
            for m in ("four", "exchange4"):
                rail = report["rail"][m]["absolute_aJ"]
                for j in range(2):
                    relative = rail[key][j] - (rail["idle"][j] if key != "idle" else 0)
                    values.append(f"{relative / 1e6:.3f}")
            label = {"idle": "Clocked idle", "all": "All enabled less idle"}.get(
                key, key.title() + " less idle"
            )
            self.row("carrier27", label, *values)
        for name, k in [
            ("Original, first", "four"),
            ("Original, refined", "fine-four"),
            ("Original, 210 nm", "edge-four"),
            ("Exchange, first", "exchange4"),
            ("Exchange, refined", "fine-exchange4"),
        ]:
            cell = data(f"manufacturing/loading/single/{k}/summary.json")
            numbers = cell["groups"]["common_data"]
            check(cell["units"] == "1e-24 F", "capacitance unit")
            self.row(
                "carrier27",
                name,
                *[numbers["exact"][u] for u in ("lower", "equal", "higher")],
                f"{float(Fraction(numbers['maximum']) / 10**9):.6f}",
            )
        bench = data("characterization/shuttle27/full.json")
        check(
            bench["outputs"]["source"] == bench["outputs"]["routed"],
            "different simulation",
        )
        total = sum(item["reads"] for item in bench["inputs"].values())
        self.row(
            "carrier27",
            "Stopped byte reads across assignments",
            f"{total:,}",
            f"{total:,}",
        )

    def two(self):
        original = data("characterization/words/records/result.json")["results"]
        for c, label in (("tt", "Typical"), ("ff", "Fast"), ("ss", "Slow")):
            val = original[c]["comparison"]
            b, s = val["first_ps"]["binary"], val["first_ps"]["skew"]
            left, right = val["delta_ps"]
            self.row(
                "word-grid",
                label,
                f"{b:,}",
                f"{s:,}",
                s - b,
                f"$[{left},{right}]$",
                f"${left - 50}$",
            )
        widths = data("characterization/width/records/result.json")
        half = {v["ps"]: v for v in original["tt"]["points"].values()}
        for arm in ("fixed", "half"):
            points = {x["ps"]: x for x in widths["new"][arm].values()}
            if arm == "fixed":
                fixed = points
            else:
                half.update(points)

        def pin(q):
            return q["measurements"]["probe"]["pin"]["period_fs"]

        for p in (1575, 1640, 1670, 1700, 1730, 1760, 1825):
            q = pin(half[p])
            values = ", ".join(
                str(half[p]["measurements"]["probe"]["reads"][k][0])
                for k in ("10", "11", "12", "13")
            )
            if p == 1700:
                self.row(
                    "word-grid",
                    "1,700",
                    850,
                    r"\multicolumn{2}{c}{" + ps(q) + " (same run)}",
                    0,
                    values,
                )
            else:
                t = pin(fixed[p])
                self.row(
                    "word-grid",
                    f"{p:,}",
                    f"{p / 2:g}",
                    ps(t),
                    ps(q),
                    f"${(t - q) / 1000:+.3f}$",
                    values,
                )
        self.phrase(
            "word-grid",
            f"{data('characterization/transport/historical.json')['local_pulses']:,} local pulses",
        )

    def thermal(self):
        table = data("external/thermal/assessment.json")
        n = table["number_per_target"]
        check(table["primary_c"] == 55 and n == 41200, "external endpoint")
        for label, key in [
            ("Always A", "always_a"),
            ("Donor medians only", "donor"),
            (r"Receiver at $25^\circ$C", "local"),
            ("Receiver plus donor ratios", "scaled"),
            (r"Extra reading at $45^\circ$C", "nearer"),
        ]:
            j = table["method_order"]["55"].index(key)
            cases = [
                counts[j]
                for layout in table["records"]["55"].values()
                for _, counts in layout
            ]
            fields = [sum(x[i] for x in cases) for i in range(8)]
            # Normalize within each board and configuration. The two widths
            # yield 400 and 424 disjoint quartets, respectively.
            rates = [
                Fraction(record[j][0], table["sensors_per_file"][name] // 4)
                for name, layout in table["records"]["55"].items()
                for _, record in layout
            ]
            check(
                n == table["receivers"] * table["quartets_per_board"]
                and len(rates) == 100,
                "sampling units",
            )
            loss = float(10000 * sum(rates) / len(rates) / table["regret_scale"])
            self.row(
                "thermal",
                label,
                f"{fields[1]:,}",
                f"{fields[4]:,} / {fields[3]:,}",
                f"{loss:,.3f}",
            )

    def clocks(self):
        result = data("characterization/transport/records/summary.json")
        check(result["physical"] is result["approved"] is False, "transfer class")
        primary = result["trials"]["original"]
        check(primary["primary"], "changed clock endpoint")
        study = data("characterization/shuttle27/records/contrast.json")
        for mode, label in (("four", "Original"), ("exchange4", "Exchanged")):
            trials = primary["layouts"][mode]["cases"]
            for policy in "abc":
                row = trials[policy]
                loss = row["loss_fs"]
                check(
                    not row["unknown"] and len(row["bit"]) == len(row["byte"]) == 8,
                    "missing capture",
                )
                self.row(
                    "transport",
                    f"{label}, {row['requested_ps']:,}",
                    ps(row["delivered_fs"][1]),
                    "--".join(map(ps, row["envelope_fs"])),
                    ps(loss) if loss else "0",
                    f"{sum(row['bit'])}/8",
                    f"{sum(row['byte'])}/8",
                )
            source = data(f"characterization/shuttle27/records/{mode}/study.json")
            for kind in ("bare", "filler", "drawing"):
                block = study["groups"][mode]["blocks"][kind]
                vals = source["blocks"][kind]["readings"]
                capacitors = {x["capacitors"] for x in vals}
                check(len(vals) == 4 and len(capacitors) == 1, "extraction repeat")
                a, b = (block["within"][z] for z in "AB")
                cross = Fraction(sum(block["cross"]), 4)
                diff = cross - Fraction(a + b, 2)
                check(
                    len(block["cross"]) == 4
                    and diff == Fraction(block["cross_minus_within"]),
                    "contrast",
                )
                original = "Exchange" if mode == "exchange4" else label
                self.row(
                    "process",
                    f"{original}, {kind}",
                    a,
                    b,
                    f"{float(cross):g}",
                    f"${float(diff):+g}$",
                    f"{capacitors.pop():,}",
                )
        survey = data("characterization/sampling/records/study.json")
        check(
            survey["different_fixed_decisions"] == 0 and not survey["physical"],
            "sampled models disagree",
        )
        for rate in (16, 32, 40, 64, 80, 100, 160, 320):
            counts = []
            for model in ("rational", "binary64"):
                values = survey["voltage_models"][model]["coverage"]
                data_row = []
                for port in ("pad", "clk"):
                    row = values[port][str(rate)]
                    check(row["all_valid"] == 32, "withheld sampler cases")
                    data_row.extend([row["any_inside"], row["all_inside"]])
                counts.append(data_row)
            check(counts[0] == counts[1], "different rate counts")
            self.row("sampling", str(rate), f"{1000 / rate:g}", *counts[0])
        proof = data("characterization/sampling/records/separation.json")
        check(
            proof["target_ps"] == 1532
            and proof["uncertainty_ps"] == 2
            and not proof["physical"],
            "separation scope",
        )
        for row in proof["models"].values():
            check(row["comparisons"] == 64, "pairing coverage")
            for key in (
                row["minimum_q_ps"]["b"],
                row["minimum_q_ps"]["c"],
                row["necessary_u_below_ps"],
                row["supremum_bound_on_lead_ps"],
                row["minimum_max_band_ps"],
                row["uniform_zero_u_bound_on_lead_ps"],
            ):
                self.phrase("sampling", f"{float(Fraction(key)):,.6f}")

    def perimeter(self):
        base = "manufacturing/panels/perimeter/records/"
        trial = data(base + "summary.json")
        check(
            trial["decision"] == "HOLD"
            and not trial["integrated"]
            and not trial["physical"],
            "perimeter status",
        )
        rows = {x["edge_nm"]: x for x in trial["selection"]}
        passing = [k for k, v in rows.items() if v["meets"]]
        check(
            sorted(rows) == list(range(210, 421, 5))
            and len(passing) == 16
            and max(passing) == trial["edge_nm"] == 285,
            "edge selection",
        )
        target = trial["target_area_nm2"]
        check(100 * target == 35 * 202080 * 154980, "layout denominator")
        for k in (210, 280, 285, 290, 420):
            x = rows[k]
            area = x["combined_nm2"]
            self.row(
                "perimeter",
                str(k),
                f"{x['count']:,}",
                f"{area / 1e6:,.6f}",
                f"{35 * area / target:.6f}\\%",
                f"${(area - target) / 1e6:+.6f}$",
            )
        for value in (target, trial["original_area_nm2"]):
            self.phrase("perimeter", f"{value / 1e6:,.6f}")
        for k in ("bare", "filler"):
            self.phrase("perimeter", f"{trial['networks'][k]['capacitors']:,}")

    def fill_cost(self):
        base = "manufacturing/panels/perimeter/records/loads/"
        choice, proof = [data(base + k + ".json") for k in ("choice", "certificate")]
        check(
            choice["evidence"] == "printed_passive_capacitors"
            and proof["evidence"] == "analytical_bound_on_printed_capacitors"
            and not choice["integrated"]
            and not choice["physical"]
            and not proof["physical"]
            and choice["units"] == proof["units"] == "1e-24 F",
            "load domains",
        )

        def ff(amount):
            return f"{float(Fraction(amount) / 10**9):.6f}"

        for title, key in (
            ("Target data", "target_data"),
            ("Target clocks", "target_clocks"),
            ("Common data", "common_data"),
            ("Common clocks", "common_clocks"),
            ("Union", "all"),
        ):
            costs, cert = [d["groups"][key] for d in (choice, proof)]
            n = cert["n"]
            counts = costs["directions"]
            (k,) = cert["closest_reciprocals"]
            check(
                sum(counts.values()) == n == costs["count"]
                and Fraction(cert["strict_minimum_advantage"]) > 0
                and 1 <= k <= n,
                "load comparison",
            )
            self.row(
                "fill-cost",
                title,
                n,
                counts["lower"],
                counts["equal"],
                counts["higher"],
                ff(cert["strict_minimum_advantage"]),
                f"$1/{k}$",
            )
        union = proof["groups"]["all"]
        for width in ("210", "285"):
            self.phrase(
                "fill-cost", "R_{" + width + "}=" + ff(union["adversarial_" + width])
            )
        check(
            union["exceptions_when_omitted_at_cap_one"] == [["lane_13.b[1]", "210"]],
            "load sensitivity",
        )
        self.phrase("fill-cost", r"lane\_13.b[1]")

    def stopped(self):
        total = 0
        for title, name in (("Original", "four"), ("Exchanged", "exchange4")):
            base = f"fpga/stopped/records/{name}/"
            trial = data(base + "summary.json")
            clk = data(base + "clocks.json")
            uart = data(base + "uart.json")
            design = trial["implementation"]
            check(
                trial["evidence"] == "fpga_simulation"
                and not trial["physical"]
                and not trial["device_tested"]
                and design["target_mhz"] == 12
                and not design["crossings_timed_as_synchronous"]
                and trial["layout"] == name
                and trial["controls"] == 16
                and clk["burst"]["core"] == 124
                and sum(clk["burst"].values()) == clk["flops"]["BURST"] == 144
                and uart["rtl"] == uart["decoded"]
                and len(uart["decoded"]) == trial["pin_frames"],
                "stopped readout",
            )
            freq = design["clock_estimates_mhz"]
            self.row(
                "stopped",
                title,
                f"{design['cells']:,}",
                f"{freq['CLK']:.3f}",
                f"{freq['BURST']:.3f}",
                f"{trial['stages']:,}",
                trial["pin_frames"],
            )
            self.phrase("stopped", f"{trial['cases']:,} controller sequences")
            total += len(uart["decoded"])
        self.phrase("stopped", f"{total} combined replies")
        self.phrase("stopped", "124 core and 20 observer registers")

    def probes(self):
        records = "asic/controlpreload/records/"
        proof = data(records + "proof.json")["results"]
        for tag, group in [("Winners", "leaders"), ("Full order", "order")]:
            levels = proof["private/" + group]["levels"]
            for label, key in [("positive", "nominal"), ("over 50 ps", "robust")]:
                row = levels[key]
                self.row(
                    "probes",
                    tag + ", " + label,
                    len(row["minimum"]),
                    ps(row["lead_fs"]),
                    ps(row["control_margin_fs"]),
                )
        for mode in ("four", "exchange4"):
            fpga = data(records + "fpga-" + mode + ".json")
            check(
                fpga["device_tested"] is False
                and len(fpga["commands"]) == 5
                and all(values[-1] == 128 for values in fpga["monitor_bytes"].values()),
                "five probes",
            )
            self.phrase(
                "probes",
                f"{fpga['controller_stages']:,} controller stages and {fpga['controller_checks']} fault controls",
            )
            self.phrase("probes", f"{fpga['replies_per_version']} replies per version")
        edge = data("characterization/edgecal/records/summary.json")
        check(
            not edge["physical"]
            and all(
                d["status"] == "not_certified"
                for d in edge["inverse_vs_fixed"].values()
            ),
            "guard assumptions",
        )
        for speed in ("16", "32", "64"):
            fields = []
            for side in ("pad", "clk"):
                val = edge["groups"][side + "/" + speed]
                fields.extend(
                    [f"{val['met']}/{val['planned']}", ps(val["largest_error_fs"])]
                )
            self.row("probes", speed, *fields)
        r = data("characterization/monitor/records/recount.json")
        self.phrase("probes", f"{r['rows']:,} time rows")
        self.phrase(
            "probes", f"{r['bit']['lanes']['True']} had the correct selected bit"
        )
        self.phrase(
            "probes",
            f"{r['target_pass_but_byte_fails']} had a definitively incorrect byte",
        )

        def band(values):
            a, b = values
            return str(a) if a == b else f"{a}--{b}"

        for name, key in [
            ("No adjustment", "conservative"),
            ("Nominal", "nominal"),
            ("Fitted", "fitted"),
        ]:
            self.row(
                "probes",
                name,
                *(
                    band(r[scope][target][key])
                    for target in ("lane_errors", "excess_cells")
                    for scope in ("bit", "byte")
                ),
            )
        root = "characterization/variation/records/paths/"
        sim = data(root + "results.json")
        corners = data(root + "corners.json")
        screen = data("characterization/variation/schedule.json")["selection"]
        self.phrase("probes", f"{screen['frame']} word and bit pairs")
        self.phrase(
            "probes", f"{screen['opposite_at_every_corner']} give a consistent reversal"
        )
        for tag, title in (("a", "Reference"), ("b", "Largest"), ("c", "Closest")):
            q = sim["levels"][tag]
            selection = screen["profiles"][tag]
            signed = selection["binary_minus_skew_fs"]
            setup = min(abs(v) for rows in signed.values() for v in rows)
            check(
                selection["name"] == q["probe"]
                and setup == selection["minimum_flip_fs"]
                and min(signed["four"]) > 0 > max(signed["exchange4"]),
                "setup contrast",
            )
            profiles = q["profiles"].values()
            first = min(
                item["assignments"]["four"]["gap_range_fs"][0] for item in profiles
            )
            second = -max(
                item["assignments"]["exchange4"]["gap_range_fs"][1] for item in profiles
            )
            check(
                sum(item["joint"]["supported"] for item in profiles) == 49,
                "device reversal",
            )
            self.row("probes", title, q["probe"][1:6], ps(setup), ps(first), ps(second))
        worst = min(
            v["costs"]["pair_only"]["range_fs"][0]
            for key, v in corners["profiles"].items()
            if key.startswith("b/")
        )
        self.phrase("probes", f"{ps(worst)} ps in summed excess")
        self.phrase(
            "probes",
            f"{corners['endpoint_vectors']:,} combinations of interval endpoints",
        )

    def assembly(self):
        base = "manufacturing/panels/"
        result = data(base + "carrier/bounds.json")
        for step in ("20", "10"):
            for label, layout in (("Original", "four"), ("Exchanged", "exchange4")):
                item = result["bounds"][layout][step]
                check(
                    item["total_upper_nm2"] + item["shortfall_lower_nm2"]
                    == result["goal_nm2"],
                    "unsupported shortfall",
                )
                self.row(
                    "carrier-bounds",
                    f"{label} & {step}",
                    *(
                        f"{item[k] / 1e6:,.6f}"
                        for k in ("total_upper_nm2", "shortfall_lower_nm2")
                    ),
                )
        totals = data(base + "wrapper/records/totals.json")
        for marker, name in (("26b", "26b, SG13G2"), ("27a", "27a, CMOS5L")):
            r = totals["records"][marker]
            w = r["windows"]
            macros = r["macros"]
            self.row(
                "carrier-bounds",
                name,
                percent(100 * r["totals_nm2"][-1] / r["nominal_nm2"]),
                w["count"],
                percent(100 * w["min_nm2"] / w["area_nm2"]),
                f"{macros['below_35']}/{macros['count']}",
            )
        sample = data(base + "wrapper/records/local.json")
        charge = 2 * result["area_nm2"]
        included = sample["current"]["interior"]["lower_nm2"]
        excluded = sample["current"]["exterior"]["lower_nm2"]
        extra = Fraction(data(base + "wrapper/records/27a/enclosure.json")["area2"], 2)
        for name, num in [
            ("D", extra),
            ("L", included),
            ("H", excluded),
            ("B", charge),
        ]:
            value = f"{float(num) / 1e6:,.6f}".replace(",", "{,}")
            self.phrase("carrier-bounds", name + "=" + value)
        lower = 100000 * (included - charge) // 640000000000
        upper = -((-100000 * (excluded + extra + charge)) // 640000000000)
        self.phrase(
            "carrier-bounds", f"{lower / 1000:.3f}\\% and {float(upper) / 1000:.3f}\\%"
        )
        choices = sample["substitutions"]["options"].values()
        self.phrase(
            "carrier-bounds", f"{sum(d['pairs'] for d in choices):,} hypothetical"
        )
        check(
            max(t["max_change_nm2"] for t in choices) == 30458465000, "support budget"
        )

    def carry(self):
        import zlib

        base = "benchmark/trace/"
        src = data(base + "receipt.json")
        for metric, label in (
            ("neural_parameters", "learned parameters"),
            ("test_decisions", "original decisions"),
            ("auxiliary_decisions", "controls"),
        ):
            self.phrase("carry-transfer", f"{src[metric]:,} {label}")
        doc = data(base + "predictions.json")
        rows = json.loads(zlib.decompress((ROOT / base / "inputs.json.z").read_bytes()))
        cases = rows["cin-32"]["results"]

        def cost(m):
            r = cases[m]["layouts"].values()
            return max(
                t["area_nm2"] * v["period_fs"] for t in r for v in t["timing"].values()
            )

        for label, key in (
            ("Direct", "default"),
            ("Neural", "neural"),
            ("Linear", "linear"),
            ("Depth rule", "depth"),
            ("Skip 2", "skip2"),
            ("Skip 8", "skip8"),
        ):
            cells = cases[key]["layouts"]
            area = cells["left"]["area_nm2"]
            check(
                area == cells["right"]["area_nm2"]
                and all(t["clean"] for t in cells.values()),
                "mirrored comparison",
            )
            self.row(
                "carry-transfer",
                label,
                f"{area / 1e6:,.4f}",
                *(
                    f"{max(v['period_fs'] for v in cells[s]['timing'].values()) / 1e6:.6f}"
                    for s in ("left", "right")
                ),
            )
        extra = cost("neural") / min(map(cost, cases)) - 1
        self.phrase("carry-transfer", f"{extra * 100:.2f}\\% excess")
        groups = doc["tasks"]
        self.phrase(
            "carry-transfer",
            f"{sum(t['fpga']['simulated'] for item in rows.values() for t in item['results'].values()):,} vector words",
        )
        for arm in ("reference", "stress", "remainder"):
            stats = [q["disagreements"] for q in groups.values() if q["arm"] == arm]
            self.phrase(
                "carry-transfer",
                f"{sum(v['count'] for v in stats)} of {sum(v['total'] for v in stats)}",
            )
        self.phrase(
            "carry-transfer", f"{doc['independent_check']['predicted']} new scores"
        )

    def transfer(self):
        record = data("benchmark/trace/scores.json")
        arms = record["arms"]
        groups = ("reference", "stress", "remainder")

        def ppm(rate):
            return f"{float(Fraction(rate)) * 100:.4f}"

        for label, k in (
            ("Direct synthesis", "default"),
            ("Neural proposal", "neural"),
            ("Fixed Skip 8", "skip8"),
            ("Unit-delay settling", "ticks"),
            ("Mapped period", "period"),
            ("Mapped product", "product"),
            ("Fitted product", "fitted"),
        ):
            rows = [arms[a]["all"]["policy"][k] for a in groups]
            self.row(
                "transfer", label, *(ppm(x["mean"]) for x in rows), rows[0]["optimal"]
            )
        for arm in groups:
            full = arms[arm]["eligible"]
            self.row(
                "transfer",
                arm.title(),
                full["size"],
                *(
                    ppm(full["policy"][m]["mean"])
                    for m in ("period", "product", "fitted")
                ),
            )
        ref = arms["reference"]["all"]
        check(
            ref["same_choice"] == 12 and Fraction(ref["mean_change"]) == 0,
            "reference choices",
        )
        for item, policy, place in (
            ("addsub-23", "product", 3),
            ("addsub-23", "period", 3),
            ("sub-51", "fitted", 5),
            ("addsub-39", "product", 5),
        ):
            selected = record["cases"][item]["decisions"][policy]
            self.phrase(
                "transfer", f"{float(Fraction(selected['regret'])) * 100:.{place}f}\\%"
            )
        u = record["uncertainty"]
        self.phrase(
            "transfer",
            f"cost less on {u['better']:,}, more on {u['worse']:,} and tied on {u['same']:,}",
        )
        self.phrase(
            "transfer",
            f"{sum(x['ok'] for x in record['engineering'].values())} passed every registered check",
        )
        dio = data("benchmark/trace/antenna.json")
        c = dio["initial_violations"]
        self.phrase(
            "transfer",
            f"All {c['clean']} prior orientations cleared the checks after adding {c['diodes']} diodes",
        )
        repair = data("benchmark/trace/followup.json")
        later = repair["antennas"]
        check(
            repair["retrospective"]
            and not repair["flags_after"]
            and not later["revised_winner_sets"]
            and not dio["revised_winner_sets"],
            "repair labels",
        )
        check(
            all(
                s["original_minima"] == s["repaired_minima"]
                for s in repair["tasks"].values()
            ),
            "changed winner",
        )
        changed = later["initial_violations"]
        self.phrase(
            "transfer",
            f"{changed['clean']} later orientations with {changed['diodes']} added diodes",
        )
        for item in (dio, later):
            lo, hi = item["period_change_fs"]
            self.phrase("transfer", f"${lo / 1000:.3f}$ to ${hi / 1000:+.3f}$ ps")
        times = data("benchmark/trace/margin.json")["pairs"]
        for key, d in times.items():
            x, y = d["initial"], d["reroute"]
            check(y["clean"], "follow-up status")
            self.phrase("transfer", f"{y['timing']['ss']['period_fs'] / 1e6:.6f} ns")
            if key == "right":
                self.phrase(
                    "transfer",
                    f"{(x['timing']['ss']['period_fs'] - 20000000) / 1000:.3f} ps",
                )
                self.phrase("transfer", f"{(y['area_nm2'] - x['area_nm2']) / 1e6:.4f}")

    def audit(self):
        self.selection()
        self.one()
        self.two()
        self.thermal()
        self.clocks()
        self.perimeter()
        self.fill_cost()
        self.stopped()
        self.probes()
        self.assembly()
        self.carry()
        self.transfer()
        print(
            dict(self.count),
            sum(self.count.values()),
            "table cells and",
            len(self.keys),
            "additional text checks",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", action="store_true")
    args = parser.parse_args()
    Tables(args.checkout).audit()
    from outcomes import products

    source = products()
    with tarfile.open(BASE / "silicon-verdict-source.tar.gz", "r:gz") as bundle:
        contents = {
            item.name: bundle.extractfile(item).read()
            for item in bundle
            if item.isfile()
        }
    for name, text in source.items():
        check(contents[name] == text.encode("ascii"), "preprint data " + name)
    if args.checkout:
        for name, body in contents.items():
            if name != "main.bbl":
                check((BASE / name).read_bytes() == body, "stale preprint " + name)
    print("Matched the preprint's quantitative tables, contrasts and placement figure")
