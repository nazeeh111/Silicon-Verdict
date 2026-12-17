"""Check the timing budget and bracket ordering on every captured clock channel."""

import argparse
import csv
import json
from fractions import Fraction as Q
from io import StringIO

from characterization.transport import decks as d
from characterization.transport import verify
from manufacturing.records import digest, formatted, require

from . import phase as p
from . import signals as sources

PIN = "03d02d1f98aaa25c03d1ee0dd24f827bc092ce9c3b263675e74a63ba99f59a97"
FILE = sources.ROOT / "study.json"
CSV = sources.ROOT / "sampling.csv"
PRECOMMIT = "405cc7fd16ca99cc7f1eb58fe4b206a3079455a5"


def bounds(entries):
    if not entries or any(not q["all_valid"] for q in entries):
        return None
    return min(Q(q["best_ps"]) for q in entries), max(Q(q["worst_ps"]) for q in entries)


def direction(choices, key, eligible):
    # No substitution of the voltage at the pad for the terminal. Even ideal
    # observation of the latter is a conditional test of this model alone.
    for level in ("c", key, "d"):
        require(len(choices[level]) == 2, "both numerical settings required")
    correction, other, guard = (bounds(choices[k]) for k in ("c", key, "d"))
    if not eligible or None in (correction, other, guard):
        return {"status": "withheld"}
    a, b = correction
    c, dmax = other
    return {
        "status": "better" if b < c else "worse" if dmax < a else "overlap",
        "worst_c_ps": str(b),
        "best_c_ps": str(a),
        "worst_other_ps": str(dmax),
        "best_other_ps": str(c),
        "guaranteed_advantage_ps": str(c - b),
    }


def single(mode, trial, level, binary64=False):
    root = sources.ROOT / "binary64" if binary64 else sources.ROOT
    folder = sources.path(mode, trial, level, root)
    raw = folder.read_bytes()
    doc = json.loads(raw)
    record, original, _ = sources.origin(mode, trial, level)
    expected = {
        "schema": "sv-clock-sampling-mv-1" if binary64 else "sv-clock-sampling-1",
        "evidence": sources.EVIDENCE,
        "approved": False,
        "physical": False,
        "plan": p.PLAN,
        "transfer": d.LOCK,
        "mode": mode,
        "trial": trial,
        "level": level,
        "receipt": digest(formatted(record)),
        "records": doc["records"],
    }
    require(
        formatted(expected) == raw and set(doc["records"]) == set(d.SETTINGS),
        "clock result binding",
    )
    traces = {}
    for setting in d.SETTINGS:
        part = doc["records"][setting]
        prev = original["results"][setting]
        name = d.slug(mode, trial, level, setting)
        require(
            part["waveform"] == prev["raw_sha256"]
            and set(part["channels"]) == set(p.RAILS)
            and 2 <= part["rows"] <= prev["rows"],
            "source binding",
        )
        for channel, node in part["channels"].items():
            label = name + "/" + channel
            cmd = prev["source"]["period_ps"]
            target = sources.target(channel, level, cmd)
            item = {"target_ps": target, "command_ps": cmd, "channel": channel}
            if "rejected" in node:
                require(set(node) == {"rejected"} and node["rejected"], "rejection")
                item.update(
                    rejected=node["rejected"],
                    rates={
                        str(n): {"all_inside": False, "all_valid": False}
                        for n in p.RATES
                    },
                )
            else:
                signal = p.Signal.restore(node["signal"])
                rises = prev["nets"][channel]["rises_fs"][-2:]
                require(
                    signal.start == p.START
                    and abs(signal.stop - prev["source"]["end_ps"]) < Q(1, 100)
                    and len(rises) == 2
                    and all(
                        abs(signal.roots[50][2 * j] * 1000 - fs) <= 1
                        for j, fs in enumerate(rises)
                    ),
                    "clock extraction drift",
                )
                item.update(
                    period_ps=str(signal.period),
                    rates={str(n): p.analyze(signal, n, target) for n in p.RATES},
                )
            traces[label] = item
    return digest(raw), traces


def totals(traces, channel, rate):
    cases = [
        rec["rates"][str(rate)] for rec in traces.values() if rec["channel"] == channel
    ]
    require(len(cases) == 32, "channel inventory")
    return {
        "all_valid": sum(x["all_valid"] for x in cases),
        "all_inside": sum(x["all_inside"] for x in cases),
        "any_inside": sum(
            "inside" in x.get("mass", {}) or x.get("knots", {}).get("inside", 0) > 0
            for x in cases
        ),
        "all_but_isolated_inside": sum(
            x.get("mass") == {"inside": "1"} and not x["all_inside"] for x in cases
        ),
        "pitch_floor_ps": str(Q(1000, rate) + p.UNCERTAINTY),
    }


def study(binary64=False):
    p.verify_plan()
    parent = verify.verify()
    ids = {}
    traces = {}
    comparisons = {}
    for mode in d.PROGRAMS:
        for test in d.TRIALS:
            for level in d.POINTS:
                key = f"{mode}/{test}/{level}"
                ids[key], items = single(mode, test, level, binary64)
                traces.update(items)
            ok = parent["trials"][test]["layouts"][mode]["decision"] != "missing"
            for rate in p.RATES:
                choices = {
                    k: [
                        traces[d.slug(mode, test, k, s) + "/clk"]["rates"][str(rate)]
                        for s in d.SETTINGS
                    ]
                    for k in d.POINTS
                }
                comparisons[f"{mode}/{test}/{rate}"] = {
                    k: direction(choices, k, ok) for k in ("a", "b")
                }
    require(
        len(ids) == len(set(ids.values())) == 16 and len(traces) == 64,
        "duplicate input",
    )
    summary = {c: {str(r): totals(traces, c, r) for r in p.RATES} for c in p.RAILS}
    return {
        "schema": "sv-uniform-phase-1",
        "plan": p.PLAN,
        "precommit": PRECOMMIT,
        "voltage": "binary64_mV" if binary64 else "rational",
        "supplement": p.SUPPLEMENT,
        "physical": False,
        "approved": False,
        "evidence": sources.EVIDENCE,
        "inputs": ids,
        "traces_sha256": digest(formatted(traces)),
        "transport_inventory": parent["inventory"],
        "coverage": summary,
        "comparisons": comparisons,
    }, traces


def table(records):
    # Report exact rational measures and distinguish all phases from a
    # full-measure set that could still have failed isolated phases.
    store = StringIO()
    out = csv.writer(store, lineterminator="\n")
    out.writerow(
        (
            "trace",
            "channel",
            "rate_GSa_s",
            "target_ps",
            "pitch_ps",
            "rejected",
            "all_valid",
            "all_inside",
            "phase_fraction_inside",
            "cells",
            "best_error_ps",
            "worst_error_ps",
            "worst_radius_about_signal_ps",
            "bad_knots",
        )
    )
    for label, row in sorted(records.items()):
        for n in p.RATES:
            x = row["rates"][str(n)]
            out.writerow(
                (
                    label,
                    row["channel"],
                    n,
                    row["target_ps"],
                    str(Q(1000, n)),
                    row.get("rejected", ""),
                    int(x["all_valid"]),
                    int(x["all_inside"]),
                    x.get("mass", {}).get("inside", "0"),
                    x.get("cells"),
                    x.get("best_ps"),
                    x.get("worst_ps"),
                    x.get("radius_about_signal_ps"),
                    sum(v for k, v in x["knots"].items() if k != "inside")
                    if "knots" in x
                    else None,
                )
            )
    return store.getvalue().encode()


def windows(trace_rows, binary64):
    from .pitch import Limits, common, confirm, present

    groups = {(c, k): [] for c in p.RAILS for k in d.POINTS}
    root = sources.ROOT / "binary64" if binary64 else sources.ROOT
    for mode in d.PROGRAMS:
        for trial in d.TRIALS:
            for level in d.POINTS:
                doc = json.loads(sources.path(mode, trial, level, root).read_bytes())
                anchor = json.loads(sources.path(mode, trial, level).read_bytes())
                for quality, part in doc["records"].items():
                    require(
                        {k: v for k, v in part.items() if k != "channels"}
                        == {
                            k: v
                            for k, v in anchor["records"][quality].items()
                            if k != "channels"
                        },
                        "waveform inputs differ",
                    )
                    for ch, node in part["channels"].items():
                        label = d.slug(mode, trial, level, quality) + "/" + ch
                        observation = trace_rows[label]
                        valid = "signal" in node
                        result = (
                            confirm(p.Signal.restore(node["signal"]), observation)
                            if valid
                            else None
                        )
                        groups[ch, level].append((observation, result))

    answer = {}
    for channel in p.RAILS:
        feasible = {}
        for level in d.POINTS:
            group = groups[channel, level]
            targets = {x["target_ps"] for x, _ in group}
            require(len(group) == 8 and len(targets) == 1, "pooled study")
            (target,) = targets
            limits = [x for _, x in group if x is not None]
            feasible[level] = (
                Limits.simultaneous(limits).permitted(target)
                if len(limits) == 8
                else []
            )
            tested = [
                n
                for n in p.RATES
                if all(row["rates"][str(n)]["all_inside"] for row, _ in group)
            ]
            require(
                present(feasible[level])["tested"] == tested,
                "continuous pitch inconsistency",
            )
        all_levels = feasible["d"]
        for level in "abc":
            all_levels = common(all_levels, feasible[level])
        answer[channel] = {
            "levels": {k: present(v) for k, v in feasible.items()},
            "including_guard": {
                k: present(common(feasible[k], feasible["d"])) for k in "abc"
            },
            "all_levels": present(all_levels),
        }
    return answer


def replay(layouts, fetch):
    for mode in layouts:
        for trial in d.TRIALS:
            for level in d.POINTS:
                for rounded in (False, True):
                    sources.compare(
                        mode,
                        trial,
                        level,
                        fetch=fetch,
                        replay=rounded,
                        binary64=rounded,
                    )


def run(record=False, raw=False, fetch=False, layout=None):
    if record:
        require(
            PIN is None and (raw or fetch) and layout is None,
            "first summary requires both raw replays",
        )
    if raw or fetch:
        replay((layout,) if layout else d.PROGRAMS, fetch)
    elif layout:
        raise ValueError("layout only applies to raw replay")
    table_files = {}
    conditions = {}
    checks = {}
    for rounded in (False, True):
        name = "binary64" if rounded else "rational"
        output = CSV.with_name("sampling-mv.csv") if rounded else CSV
        study_record, traces = study(rounded)
        table_files[output] = table(traces)
        study_record["csv"] = digest(table_files[output])
        study_record["windows"] = windows(traces, rounded)
        conditions[name] = study_record
        checks[name] = [
            (value["all_valid"], value["all_inside"])
            for _, r in sorted(traces.items())
            for _, value in sorted(r["rates"].items())
        ]
    pairs = list(zip(checks["rational"], checks["binary64"], strict=True))
    require(len(pairs) == 512, "fixed rate inventory")
    result = {
        "schema": "sv-sampler-check-1",
        "voltage_models": conditions,
        "plan": p.PLAN,
        "supplement": p.SUPPLEMENT,
        "different_fixed_decisions": sum(a != b for a, b in pairs),
        "physical": False,
        "approved": False,
        "evidence": sources.EVIDENCE,
    }
    body = formatted(result)
    files = {FILE: body, **table_files}
    if record:
        require(not any(path.exists() for path in files), "existing summary")
        for path, content in files.items():
            with path.open("xb") as out:
                out.write(content)
    else:
        require(digest(body) == PIN, "sampling ledger")
    require(
        all(path.read_bytes() == buf for path, buf in files.items()),
        "different summary",
    )
    print("PHASE", digest(body), result["different_fixed_decisions"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("record", "raw", "fetch"):
        parser.add_argument("--" + arg, action="store_true")
    parser.add_argument("--layout", choices=d.PROGRAMS)
    opts = parser.parse_args()
    run(opts.record, opts.raw, opts.fetch, opts.layout)
