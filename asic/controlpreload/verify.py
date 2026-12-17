"""Second reader for the private-write test. Never edits a timing result.

Decode control launch activity independently. Disjunctions establish the
maximal menu, futility of a tighter margin and minimum suite cardinality.
"""

import argparse
import csv
import json
from pathlib import Path

from bench.fourpair import certificate as sat
from bench.model import digest, require, sha
from benchmark.assignment import study

HERE = Path(__file__).resolve().parent
ROOT = HERE / "records"
VIEWS = ("ff", "tt", "ss")
LIMIT = 50001


def dependencies():
    result = {}
    for bit in (*range(48), *range(112, 124)):
        bank, j = divmod(bit, 8)
        src = {bit}
        if bank == 2:
            src.add(16 + (j - 1) % 8)
        if bank == 3:
            src.add(24 + (j + 1) % 8)
        if bit in (121, 122):
            src.add(bit - 1)
        result[bit] = src
    return result


def launched(a, b, private):
    # Bit masks for the change on edge one. A and the enables are held.
    q = 1 if private else b
    forward = b ^ (((b * 2) & 255) + (b < 128))
    reverse = q ^ ((q // 2) + 128 * (q % 2 == 0))
    return int.from_bytes(
        bytes([a ^ b, a, forward, reverse, 255, b ^ (255 - a)] + [0] * 8 + [a, 1]),
        "little",
    )


def verify_clocks(doc, points):
    require(sha(ROOT / "active.csv") == doc["control_sha256"], "changed active rows")
    sources = dependencies()
    masks = {dst: sum(1 << j for j in src) for dst, src in sources.items()}
    absent = {*range(8), *range(40, 48), 120}
    known = {}
    for mode in sat.MODES:
        asic = study.original(study.ROOT / mode / (mode + ".json"), study.PINS[mode])
        summary = doc["designs"][mode]
        require(
            summary["control_sources"]
            == {str(i): sorted(v) for i, v in sources.items()},
            "different structural fan-in",
        )
        for view in VIEWS:
            raw = asic["answers"]["static"][view]["registers"]["held_max"]
            require(
                set(range(124)) - set(map(int, raw)) == absent,
                "different unconstrained endpoints",
            )
            known[mode, view] = {
                i: raw[str(i)]["fs"] for i in sources if i not in absent
            }
    result = {}
    with (ROOT / "active.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            tag, mode, policy = row["case"], row["layout"], row["policy"]
            require(tag in points and policy in ("broadcast", "private"), "wrong probe")
            word = int(tag[1:6])
            changed = launched(word % 256, word // 256, policy == "private")
            selected = [j for j, m in masks.items() if j not in absent and changed & m]
            require(
                sum(1 << j for j in selected) == int(row["retained_state_bit_mask"]),
                "launch set",
            )
            for v in VIEWS:
                ceiling = max(known[mode, v][j] for j in selected)
                key = (tag, mode, v, policy)
                require(
                    ceiling == int(row[v + "_fs"]) and key not in result, "wrong cost"
                )
                result[key] = ceiling
    require(len(result) == 9816, "missing per-probe clocks")
    return result


def controls(samples, tests):
    # Reverse implications for the monitor screen. For each selected
    # reference time we need a sufficiently late example in every copy.
    clauses = set()
    for lane in tests:
        mode, view, _ = lane
        hot = {}
        for i, row in enumerate(samples):
            required = row[mode, view, "clock"] + LIMIT
            if required not in hot:
                hot[required] = sum(
                    1 << j for j, probe in enumerate(samples) if probe[lane] >= required
                )
            ok = hot[required]
            if not ok & (1 << i):
                clauses.add((i, ok))
    return sorted(clauses)


def direct(lookup, keys, pairs, guard):
    def worst(position):
        return max(lookup[k][position] for k in keys)

    lead = min(worst(y) - worst(x) for x, y in pairs)
    margin = min(worst((m, v, j)) - worst((m, v, "clock")) for m, v, j in guard)
    return lead, margin


def detail(data, keys, target):
    response = {}
    for mode in sat.MODES:
        for view in VIEWS:

            def interval(metric, mode=mode, view=view):
                return max(data[t][mode, view, metric] for t in keys)

            order = target[mode]["static"][view]["worst_fs"]
            copies = [interval(n) for n in range(6, 14)]
            clock = interval("clock")
            response[mode + "/" + view] = {
                "methods_fs": {n: interval(n) for n in order},
                "lanes_fs": copies,
                "reference_fs": clock,
                "margin_fs": min(copies) - clock,
                "witnesses": {
                    str(n): min(
                        t for t in keys if data[t][mode, view, n] == interval(n)
                    )
                    for n in range(6, 14)
                },
            }
    return response


def audit(doc, target, points, clocks, policy, question, solve):
    table = {}
    lookup = {}
    for tag in sorted(points):
        row = {
            **points[tag],
            **{
                (m, v, "clock"): clocks[tag, m, v, policy]
                for m in sat.MODES
                for v in VIEWS
            },
        }
        signature = tuple(
            row[m, v, j]
            for v in VIEWS
            for m in sat.MODES
            for j in (*range(6, 14), "clock")
        )
        table.setdefault(signature, []).append(tag)
        lookup[tag] = row
    groups = list(table.values())
    owner = {tag: i for i, g in enumerate(groups) for tag in g}
    samples = [lookup[g[0]] for g in groups]
    n = len(samples)
    report = doc["policies"][policy]
    require(n == report["distinct_profiles"], "profile partition")
    record = report["targets"][question]
    tests, guard = sat.tests(target, VIEWS, question == "order")
    reference = controls(samples, guard)
    peak = record["maximum_lead_fs"]
    query = sat.Solver(n)
    # Also ask whether even the reference requirements alone are possible.
    alone = [(None, (1 << n) - 1), *reference]
    widest = sat.close(alone, n)
    query.verify(alone, widest, None)
    require((peak is not None) == bool(widest), "control-only feasibility")
    levels = {"nominal": 1, "robust": LIMIT}
    if peak is not None:
        levels.update(optimal=peak, tighter=peak + 1)
    require(set(levels) == set(record["levels"]), "missing comparison")
    answers = {}
    for kind, threshold in levels.items():
        check = record["levels"][kind]
        clauses = [*reference, *sat.encoding(samples, tests, {}, threshold, False)]
        active = sat.close(clauses, n)
        retained = sorted(x for i in sat.indexes(active) for x in groups[i])
        removed = [key for group in check["removed_by_round"] for key in group]
        require(
            threshold == check["minimum_fs"]
            and len(retained) == check["greatest_size"]
            and sorted(retained + removed) == sorted(points)
            and digest(("\n".join(retained) + "\n").encode())
            == check["surviving_keys_sha256"]
            and bool(active) == (peak is not None and threshold <= peak),
            "different maximal solution",
        )
        answer = {"viable": len(retained), "implications": len(clauses)}
        least = None
        if retained:
            example = check["example"]
            require(
                sat.supported(clauses, active)
                and set(example) <= set(retained)
                and direct(lookup, example, tests, guard)
                == (check["example_lead_fs"], check["example_guard_fs"])
                and check["example_lead_fs"] >= threshold
                and check["example_guard_fs"] >= LIMIT,
                "wrong example",
            )
            least = sat.minimum(clauses, active, len(example))
            keys = [groups[j][0] for j in sat.indexes(least)]
            require(len({owner[k] for k in keys}) == len(keys), "redundant witness")
            lead, margin = direct(lookup, keys, tests, guard)
            require(lead >= threshold and margin >= LIMIT, "infeasible witness")
            answer.update(
                minimum=keys,
                lead_fs=lead,
                control_margin_fs=margin,
                contexts=detail(lookup, keys, target),
            )
        answers[kind] = answer
        query.verify(clauses, active, least)
    return {
        "levels": answers,
        "control_only_feasible": bool(widest),
        **query.finish(solve),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solve", action="store_true")
    parser.add_argument("--record", action="store_true")
    opts = parser.parse_args()
    doc = json.loads((ROOT / "summary.json").read_bytes())
    require(
        sha(HERE / "plan.md") == doc["plan_sha256"]
        and doc["physical"] is doc["approved"] is False,
        "wrong scope",
    )
    target, lookup = sat.inputs()
    clocks = verify_clocks(doc, lookup)
    results = {}
    for policy in ("broadcast", "private"):
        for objective in ("leaders", "order"):
            key = policy + "/" + objective
            report = audit(doc, target, lookup, clocks, policy, objective, opts.solve)
            results[key] = report
            for name, x in report["levels"].items():
                print(
                    key,
                    name,
                    x.get("minimum"),
                    x.get("lead_fs"),
                    x.get("control_margin_fs"),
                    flush=True,
                )
    output = {
        "schema": "sv-preload-proof-1",
        "source": sha(ROOT / "summary.json"),
        "evidence": "conditional_asic_simulation",
        "approved": False,
        "physical": False,
        "queries": sum(len(case["answers"]) for case in results.values()),
        "results": results,
    }
    record = (json.dumps(output, sort_keys=True, indent=2) + "\n").encode()
    file = ROOT / "proof.json"
    if opts.record:
        with file.open("xb") as stream:
            stream.write(record)
    require(record == file.read_bytes(), "different independent replay")
    print(
        output["queries"],
        "checks with Z3 and cvc5" if opts.solve else "checks reconstructed, no solvers",
        digest(record),
    )


if __name__ == "__main__":
    main()
