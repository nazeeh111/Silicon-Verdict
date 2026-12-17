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
        with tarfile.open(BASE / "silicon-verdict-source.tar.gz", "r:gz") as bundle:
            for f in bundle:
                if f.isfile() and re.fullmatch("[a-z0-9-]+[.]tex", f.name):
                    body = bundle.extractfile(f).read()
                    if full:
                        check(
                            body == (BASE / f.name).read_bytes(),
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

    def audit(self):
        self.selection()
        self.one()
        self.two()
        self.thermal()
        self.clocks()
        self.perimeter()
        self.fill_cost()
        self.stopped()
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
    Tables(parser.parse_args().checkout).audit()
