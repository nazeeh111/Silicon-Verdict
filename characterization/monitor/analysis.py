"""Materialize the registered comparisons and a long form diagnostic table."""

import argparse
import csv
import io
from collections import Counter
from itertools import product

from manufacturing.records import digest, formatted, require

from . import decisions as rules
from . import decks, verify
from . import forecast as f

JSON = verify.BASE / "findings.json"
CSV = verify.BASE / "lanes.csv"


def projected(matrix):
    expected = {"/".join(k) for k in verify.batches()}
    require(set(matrix) == expected and len(expected) == 20, "closed batch inventory")
    results = {mode: {tag: {} for tag in f.TAGS} for mode in f.MODES}
    for k, item in matrix.items():
        mode, index, part = k.split("/")
        tag = f.TAGS[f.IDS.index(index)]
        require(
            item["assignment"] == mode
            and tag == item["probe"]
            and item["batch"] == part
            and item["physical"] is item["approved"] is False
            and item["schedule"] == decks.LOCK
            and item["evidence"] == "simulated_sequential_closure"
            and set(item["responses"]) == set(f.BATCHES[part]),
            "batch identity",
        )
        for trial, response in item["responses"].items():
            require(
                [z["lane"] for z in response["lanes"]] == list(range(6, 14)),
                "lane order",
            )
            results[mode][tag][trial] = response
    return results


def diagnostic(probe):
    """Low minus sham. Compare the voltage outcomes before any veto is masked."""
    a, b = probe["low"], probe["sham"]
    ok = rules.guard_ok(probe["guard"]) and a["valid"] and b["valid"]
    return {
        "valid_pair": ok,
        "private_valid": a["valid"],
        "sham_valid": b["valid"],
        "private_controls": [z["controls"] for z in a["veto"]],
        "sham_controls": [z["controls"] for z in b["veto"]],
        "missing_arithmetic_bytes": [
            x["lane"]
            for x, y in zip(a["lanes"], b["lanes"], strict=True)
            if None in (x["observed"], y["observed"])
        ],
        "different_arithmetic_bytes": [
            x["lane"]
            for x, y in zip(a["lanes"], b["lanes"], strict=True)
            if None not in (x["observed"], y["observed"])
            and x["observed"] != y["observed"]
        ],
        "private_minus_sham_aJ": [
            x - y for x, y in zip(a["rail_aJ"], b["rail_aJ"], strict=True)
        ]
        if ok
        else None,
    }


def sums(intervals):
    return [sum(col) for col in zip(*intervals, strict=True)]


def combine(tables):
    decisions = [
        row for mode in f.MODES for row in tables[mode]["primary"]["cuts"].values()
    ]
    statuses = Counter(d["status"] for d in decisions)
    require(sum(statuses.values()) == 6, "six scheduled cuts")
    overall = (
        "refuted"
        if statuses["refuted"]
        else "match"
        if statuses["match"] == 6
        else "unresolved"
    )
    tests = [tables[m]["held_out"] for m in f.MODES]
    return {
        "cuts": 6,
        "exact": statuses["match"],
        "refuted": statuses["refuted"],
        "unresolved": statuses["unresolved"],
        "vetoed": statuses["vetoed"],
        "joint_pass_prediction": overall,
        "grid": rules.joint(*(tables[m]["primary"] for m in f.MODES)),
        "prospective_words": list(f.TAGS[1:]),
        "lane_decisions": 192,
        "held_out_errors": {
            p: sums(t["lane_predictions"][p]["errors"] for t in tests)
            for p in rules.RULES
        },
        "correction_minus_comparator": {
            p: sums(t["paired"][p]["after_minus_before_errors"] for t in tests)
            for p in rules.RULES[:-1]
        },
        "fixed_choice_excess_failures": {
            p: sums(t["pick_excess"][p] for t in tests) for p in rules.RULES
        },
        "single_method_excess_failures": {
            m: sums(t["methods"][m]["excess"] for t in tests) for m in f.METHODS
        },
    }


def evaluate(data, study):
    tables = {}
    for end in rules.ENDPOINTS:
        panels = {}
        for mode, rows in data.items():
            forecast = study["assignments"][mode]
            panels[mode] = {
                "primary": rules.partition(rows, forecast, end),
                "held_out": rules.held_out(rows, forecast, end),
            }
        tables[end] = {"assignments": panels, "summary": combine(panels)}
    all_rows = [
        r for runs in data.values() for row in runs.values() for r in row.values()
    ]
    require(len(all_rows) == 50, "sample count")
    return {
        "schema": "sv-monitor-comparison-1",
        "evidence": "simulated_sequential_closure",
        "physical": False,
        "approved": False,
        "training_admission": False,
        "schedule": decks.LOCK,
        "index": verify.PIN,
        "prediction_target": "bit",
        "secondary_diagnostic": "same bit forecasts scored against entire bytes",
        "responses": len(all_rows),
        "vetoed": sum(not v["valid"] for v in all_rows),
        "failed_guards": [
            [m, t]
            for m, t in product(f.MODES, f.TAGS)
            if not rules.guard_ok(data[m][t]["guard"])
        ],
        "resolution_differences": sum(
            len(v["resolution_disagreements"]) for v in all_rows
        ),
        "unresolved_bits": sum(len(v["unresolved"]) for v in all_rows),
        "sham": {m: {tag: diagnostic(data[m][tag]) for tag in f.TAGS} for m in f.MODES},
        **tables,
    }


def sheet(data, study):
    body = io.StringIO()
    writer = csv.writer(body, lineterminator="\n")
    writer.writerow(
        [
            "evidence",
            "mode",
            "probe",
            "a",
            "q0",
            "target",
            "trial",
            "monitor",
            "period_ps",
            "lane",
            "method",
            "expected",
            "observed",
            "observed_bit",
            "control_ok",
            "guard_ok",
            "bit_pass",
            "byte_pass",
            "secondary_population",
            "disagreement_indices",
            "unknown_indices",
            "bank_base_aJ",
            "bank_fine_aJ",
            *rules.RULES,
        ]
    )
    for m, tag, trial in product(
        f.MODES, f.TAGS, ("guard", "low", "middle", "high", "sham")
    ):
        run = data[m][tag]
        record = run[trial]
        spec = study["assignments"][m]
        source = spec["probes"][tag]
        for i, x in enumerate(record["lanes"]):
            writer.writerow(
                [
                    "simulation",
                    m,
                    tag,
                    source["a"],
                    source["b"],
                    source["bit"],
                    trial,
                    source["b"] if trial == "sham" else 1,
                    source["periods_ps"][trial],
                    x["lane"],
                    spec["roles"][i],
                    x["expected"],
                    x["observed"],
                    x["selected_bit"],
                    record["valid"],
                    rules.guard_ok(run["guard"]),
                    x["bit_pass"],
                    x["byte_pass"],
                    source["held_out_in_calibration"] and trial in f.POINTS,
                    " ".join(map(str, record["resolution_disagreements"])),
                    " ".join(map(str, record["unresolved"])),
                    *record["rail_aJ"],
                    *(source["bit_predictions"][k][trial][i] for k in rules.RULES),
                ]
            )
    return body.getvalue().encode()


def main(record=False):
    book = decks.read()["forecasts"]
    data = projected(verify.locked())
    stats = evaluate(data, book)
    for dest, raw in ((JSON, formatted(stats)), (CSV, sheet(data, book))):
        if record:
            with dest.open("xb") as out:
                out.write(raw)
        require(dest.read_bytes() == raw, "report drift")
        print(dest.name, digest(raw))
    print("Primary selected bits", stats["bit"]["summary"])
    print("Byte diagnostic", stats["byte"]["summary"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    main(parser.parse_args().record)
