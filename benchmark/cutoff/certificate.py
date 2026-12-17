"""Reconstruct choices and replay certificates without importing any planner code."""

import argparse
import hashlib
import itertools
import json
import random
from collections import Counter
from fractions import Fraction
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
DATA = HERE / "records"
PAST = HERE.parent / "representation/records"
INITIAL = "4f0dcf5b29b84c9065cce00c8cd6f005349a5765"
SECOND = "f82947335b7325204ee5a440017d4c46271457ac"
FORECAST = "419a86cd0609c434628f9a1993fd745dae79c189f64fc570e0b3f91633d975c5"
SEAL = "b9e80bbb3f2b9742765f0fed3a3362df46423afd7189c725f430e8b4af9fce4e"
STAGES = {
    "base-left": 49846172359,
    "base-right": 49846195032,
    "names-left": 49846232864,
    "names-right": 49846264784,
}
ARCHIVES = {
    "base-left": "88b416dce8791b546ad132b5c9e1b48bc3d810d3",
    "base-right": "f665338771dcfa69cce04903b12b59acea6590ec",
    "names-left": "e07100babe19df70d062599359d97cdb64332488",
    "names-right": "c30664f4ebd18decba8854d51ffd12d74688f61c",
}
M = ("signed", "split", "direct", "binary", "fold")
K = list(STAGES)
LIMIT = 20000000
SELECTIONS = ("canonical", "historical", "adaptive", "one_shot")
# Taken from 0ff4e5a3c03c46debc7f614a416477c692a5b715 after the study.
PUBLISHED_INDEX = "c79cb319d1f72fd0484ad30bb20b174a8c5da75daeaabafae4d0e4a3a824e81e"
PUBLISHED_PROOFS = "1ba78d6de5684b70a56f152cb3e902b1e9c3101905d38909d4a089ff25569970"


def check(test, reason):
    if not test:
        raise ValueError("audit: " + reason)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def identity(path):
    return digest(path.read_bytes())


def load(key, folder=DATA):
    return json.loads((folder / (key + ".json")).read_bytes())


def read_stage(k):
    doc = load(k)
    meta = load(k + "-receipt")
    m = meta["manifest"]
    job = str(49840655485 if k == "map" else STAGES[k])
    revision = INITIAL if k == "map" else SECOND
    check(
        m["conclusion"] == "success"
        and m["run_attempt"] == 1
        and m["head_sha"] == revision
        and m["artifacts"][0]["name"] == "audit-cutoff-" + k + "-" + revision
        and m["html_url"]
        == "https://github.com/nazeeh111/Silicon-Verdict/actions/runs/" + job
        and meta["pin"]["run"] == job
        and digest((json.dumps(m, indent=2, sort_keys=True) + "\n").encode())
        == meta["pin"]["manifest_sha256"],
        "run binding",
    )
    prefix = "audit/cutoff/records/"
    check(
        m["files"][prefix + "panel.json"] == identity(DATA / (k + ".json"))
        and doc["book"] == identity(DATA / "programs.json")
        and doc["phase"] == k
        and doc["before"] == (None if k == "map" else FORECAST)
        and doc["physical"] is doc["approved"] is False,
        "result provenance",
    )
    check(
        len(doc["observations"]) == 440
        and all(
            x["snapshot"] == m["files"][prefix + i + ".json"]
            for i, x in doc["observations"].items()
        ),
        "incomplete panel",
    )
    return doc["observations"]


def key(s):
    return tuple(map(int, s[1:].split("x")))


def describe(row):
    d = row["map"]["ideal"]
    slack = d["setup_slack_fs"]
    check(len(slack) == 8 and LIMIT - min(slack) == d["period_fs"], "ideal projection")
    return (d["period_fs"], d["limit_violations"], tuple(v - min(slack) for v in slack))


def historical():
    issued = load("training")
    labels = load("map", PAST)["observations"]
    raw = [load("recovered/" + s, PAST)["observations"] for s in K]
    repeated = [load("repeats/" + s, PAST)["observations"] for s in K]
    sample = sorted(load("programs", PAST)["programs"], key=key)
    profiles = {m: [] for m in M}
    groups = []
    for j, t in enumerate(sample):
        methods = {}
        for m in M:
            design = t + "_" + m
            I, flags, slacks = describe(labels[design])
            y = []
            for first, again in zip(raw, repeated, strict=True):
                x = first[design]
                check(
                    x["issues"] == again[design]["issues"] == []
                    and x["routed"] == again[design]["routed"],
                    "training eligibility",
                )
                y.append(x["routed"]["views"]["tt"]["period_fs"])
            methods[m] = (I, y)
            errors = tuple(v - I for v in y)
            profiles[m].append((I, flags, slacks, errors))
            rec = issued["profiles"][m][j]
            check(
                rec["task"] == t
                and tuple(rec["discrepancy"]) == errors
                and rec["descriptor"]
                == {"ideal": I, "limits": flags, "spread": list(slacks)},
                "development profile",
            )
        groups.append(methods)
    check(len(sample) == 32, "prior size")
    return profiles, groups


def costs(groups):
    # Count the number of indices visited in every fixed order by the
    # prefix that survives strictly below the incumbent.
    totals = {m: [0] * 24 for m in M}
    for group in groups:
        sequence = sorted(M, key=lambda m: group[m][0])
        for idx, m in enumerate(sequence[1:], 1):
            cutoff = min(max(group[u][1]) for u in sequence[:idx])
            vec = group[m][1]
            for j, perm in enumerate(itertools.permutations(range(4))):
                totals[m][j] += 1 + sum(
                    all(vec[z] < cutoff for z in perm[:n]) for n in (1, 2, 3)
                )
    return totals


def issue():
    check(
        identity(DATA / "forecast.json") == FORECAST
        and identity(HERE / "forecast-inputs.json") == SEAL,
        "second lock",
    )
    for name, h in load("forecast-inputs", HERE).items():
        check(identity(HERE / name) == h, "unpublished input")
    for name, h in load("inputs", HERE).items():
        check(identity(HERE.parents[1] / name) == h, "changed dependency")
    prior = load("programs", PAST)
    used = set(prior["sample"] + prior["stress"])
    ordered = [
        f"k{a}x{b}"
        for a, b in itertools.combinations(range(97, 128, 2), 2)
        if f"k{a}x{b}" not in used
    ]
    forecast = load("forecast")
    book = load("programs")
    panel = read_stage("map")
    check(
        len(ordered) == 88
        and ordered == book["sample"]
        and set(ordered) == set(forecast["selected"]) == set(book["programs"]),
        "test membership",
    )
    profiles, dev = historical()
    prior_cost = costs(dev)
    permutations = list(itertools.permutations(range(4)))
    for m, v in prior_cost.items():
        check(
            tuple(forecast["fixed"][m]) == permutations[v.index(min(v))], "fixed order"
        )
    descriptors = {}
    for t in ordered:
        grouped = {m: panel[t + "_" + m] for m in M}
        observed = {m: describe(r) for m, r in grouped.items()}
        descriptors[t] = observed
        v = forecast["selected"][t]
        check(v["visit"] == sorted(M, key=lambda m: observed[m][0]), "program order")
        for m in M:
            period, flags, slacks = observed[m]
            check(
                forecast["descriptors"][t][m]
                == {"ideal": period, "limits": flags, "spread": list(slacks)},
                "decision inputs",
            )
            record = grouped[m]
            check(
                record["map"]["proof"] is True
                and record["fpga"]["sat"] == "pass"
                and record["fpga"]["rtl_sha256"]
                == record["map"]["rtl"]
                == book["programs"][t][m]["source"],
                "program proof",
            )
            check(
                Fraction(v["calibrated_fs"][m])
                == period + Fraction(v["adjustment_fs"][m]),
                "correction",
            )
        for rule in ("ideal", "ticks", "depth", "fpga", "calibrated"):
            if rule == "ideal":
                rank = {m: observed[m][0] for m in M}
            elif rule == "calibrated":
                rank = {m: Fraction(v["calibrated_fs"][m]) for m in M}
            elif rule == "fpga":
                rank = {
                    m: median(grouped[m]["fpga"][f"seed_{i}_ps"] for i in (29, 11, 47))
                    for m in M
                }
            else:
                rank = {m: grouped[m]["fpga"][rule] for m in M}
            check(v["pick"][rule] == min(M, key=rank.get), "wrong pre-layout pick")
        for i, j in itertools.combinations(M, 2):
            check(
                v["pairs"][i + "+" + j] == min((i, j), key=lambda m: observed[m][0]),
                "pair selection",
            )
    print(
        "Verified",
        len(ordered),
        "unused functions and all pre-layout choices",
        flush=True,
    )
    return descriptors, profiles, prior_cost, forecast, panel


def blind(proof):
    # For any missing cell, try 1 fs everywhere and 20 ns everywhere.
    # Monotonicity makes these two completions sharp bounds on the optimum.
    check(
        isinstance(proof, dict)
        and proof.get("winner") in M
        and type(proof.get("calls")) is int
        and type(proof.get("optimum")) is int
        and isinstance(proof.get("trace"), list)
        and len(proof["trace"]) == proof["calls"]
        and 8 <= proof["calls"] <= 20,
        "invalid proof header or query accounting",
    )
    cells = {}
    for item in proof["trace"]:
        check(isinstance(item, list) and len(item) == 3, "invalid observation")
        method, j, x = item
        check(
            method in M
            and type(j) is int
            and 0 <= j < 4
            and (method, j) not in cells
            and type(x) is int
            and 1 <= x <= LIMIT,
            "invalid certificate entry",
        )
        cells[method, j] = x
    check(
        1 < proof["optimum"] < LIMIT,
        "non-interior optimum",
    )
    for fill in (1, LIMIT):
        values = {m: max(cells.get((m, i), fill) for i in range(4)) for m in M}
        check(
            values[proof["winner"]] == min(values.values()) == proof["optimum"],
            "unproved optimum",
        )
    return cells


def decode_proof(raw):
    def unique(pairs):
        fields = {}
        for name, value in pairs:
            check(name not in fields, "duplicate field")
            fields[name] = value
        return fields

    return json.loads(raw, object_pairs_hook=unique)


def match_export(proof, catalog):
    """Match a complete or masked browser proof to a replayed published schedule.

    A mask can hide extra observations. It cannot change their acquisition order.
    The length of a surviving certificate is not the cost of running the policy.
    """
    blind(proof)
    check(
        set(proof)
        == {
            "winner",
            "optimum",
            "calls",
            "trace",
            "task",
            "strategy",
            "unit",
            "source",
            "approved",
            "physical",
        }
        and proof["source"] == PUBLISHED_INDEX
        and proof["unit"] == "fs"
        and proof["approved"] is proof["physical"] is False,
        "expected an unapproved simulated export in femtoseconds from the published index",
    )
    key = proof["task"]
    name = proof["strategy"]
    check(
        type(key) is str and key in catalog and name in (*SELECTIONS, "witness"),
        "unknown task or schedule",
    )
    answer = catalog[key]
    ref = answer["witness"] if name == "witness" else answer["formal"][name]
    check(
        proof["winner"] == ref["winner"] and proof["optimum"] == ref["optimum"],
        "published answer mismatch",
    )
    pending = iter(ref["trace"])
    check(
        all(row in pending for row in proof["trace"]),
        "not an ordered subset of the published observations",
    )
    return ref["calls"]


def best_next(source, threshold, seen, library):
    q, bits, z = source

    def distance(row):
        s, d, y, err = row
        return (
            abs(s - q)
            + 50000 * abs(min(12, d) - min(12, bits))
            + Fraction(sum(abs(z[i] - y[i]) for i in range(8)), 8)
            + 4 * sum(abs(x - q - err[j]) for j, x in seen.items())
        )

    refs = sorted(library, key=distance)[:8]

    def criterion(order):
        def length(err):
            for i, c in enumerate(order):
                if err[c] >= threshold - q:
                    return i + 1
            return len(order)

        return (
            sum(length(row[3]) for row in refs),
            -sum(row[3][order[0]] for row in refs),
            order,
        )

    return min(itertools.permutations(sorted(set(range(4)) - set(seen))), key=criterion)


def verify_query(s, proof, observed, profiles, fixed, source):
    cells = blind(proof)
    check(all(source[m][j] == x for (m, j), x in cells.items()), "changed query")
    pos = 0
    incumbent = None
    winner = None
    for m in sorted(M, key=lambda y: observed[y][0]):
        visible = {}
        if incumbent is None or s == "canonical":
            policy = list(range(4))
        elif s == "historical":
            policy = list(fixed[m])
        else:
            policy = list(best_next(observed[m], incumbent, visible, profiles[m]))
        while policy:
            j = policy.pop(0)
            method, index, value = proof["trace"][pos]
            check((method, index) == (m, j), "query not determined by prefix")
            pos += 1
            visible[j] = value
            if incumbent is not None and value >= incumbent:
                break
            if s == "adaptive" and policy and incumbent is not None:
                policy = list(best_next(observed[m], incumbent, visible, profiles[m]))
        if incumbent is None or max(visible.values()) < incumbent:
            check(len(visible) == 4, "empty incumbent")
            incumbent = max(visible.values())
            winner = m
    check(
        pos == len(cells)
        and winner == proof["winner"]
        and incumbent == proof["optimum"],
        "wrong stopping time",
    )


def period(row):
    routed = row["routed"]
    g = routed["connectivity"]
    check(
        g["nets"] == routed["nets"] > 0
        and g["terminals"] >= 2 * g["nets"]
        and g["nodes"] >= g["terminals"]
        and g["resistors"] > 0
        and routed["cap_af"] > 0,
        "geometry",
    )
    ok = not (
        routed["antenna"]
        or routed["drc"]
        or g["different_pins"]
        or g["disconnected"]
        or g["sta_exceptions"]
    )
    for k in ("tt", "ff", "ss"):
        q = routed["views"][k]
        a = q["setup_slack_fs"]
        b = q["hold_slack_fs"]
        check(
            len(a) == len(b) == 8
            and LIMIT - min(a) == q["period_fs"]
            and q["hold_fs"] == min(b),
            "endpoint timing",
        )
        ok = (
            ok
            and min(a + b) >= 0
            and not q["limit_violations"]
            and not q["missing_checks"]
            and q["signal_annotation"] is True
        )
    check((ok and routed["eligible"]) == (not row["issues"]), "eligibility")
    return routed["views"]["tt"]["period_fs"] if ok and routed["eligible"] else None


def differences(delta, meta):
    size = len(delta)
    check(
        meta["total"] == sum(delta)
        and Fraction(meta["mean"]) == Fraction(sum(delta), size),
        "signed difference",
    )
    rng = random.Random(881760)
    estimates = sorted(
        sum(rng.choice(delta) for _ in range(size)) for _ in range(10000)
    )
    check(
        list(map(Fraction, meta["resampled"]))
        == [Fraction(estimates[k], size) for k in (249, 9749)],
        "bootstrap",
    )
    if size > 1:
        deleted = [
            Fraction(sum(delta[:j] + delta[j + 1 :]), size - 1) for j in range(size)
        ]
        check(
            list(map(Fraction, meta["delete_one"])) == [min(deleted), max(deleted)],
            "influence",
        )


def chronology():
    check(
        identity(DATA / "dispatch.json")
        == "2c4da833c82454893897261ab17c522485a52f73debb9ea7a71789a93622d4c0"
        and identity(DATA / "routing.json")
        == "241162d14d752738f63c240ca9058e0814aada5b8224b134eb143ec0194992d3",
        "assignment records",
    )
    published = load("dispatch")
    policy_run = published["49845673039"]
    jobs = load("routing")
    check(
        jobs["forecast"] == FORECAST
        and jobs["second"] == SEAL
        and set(jobs["jobs"]) == set(K),
        "public freeze",
    )
    first = load("map-receipt")["manifest"]
    check(
        first["updated_at"] < policy_run["created_at"] <= policy_run["updated_at"]
        and policy_run["conclusion"] == "success"
        and policy_run["head_sha"] == SECOND
        and policy_run["path"] == ".github/workflows/cutoff-audit.yml",
        "prediction audit",
    )
    for context, number in STAGES.items():
        marker = jobs["jobs"][context]
        metadata = published[str(number)]
        expected = published[str(number) + "/artifacts"]["artifacts"]
        record = load(context + "-receipt")
        manifest = record["manifest"]
        check(
            record["pin"]["commit"] == ARCHIVES[context]
            and len(expected) == len(manifest["artifacts"]) == 1
            and all(manifest["artifacts"][0][k] == v for k, v in expected[0].items()),
            "artifact evidence",
        )
        check(
            metadata["head_sha"] == marker["source"] == SECOND
            and marker["run"] == str(number)
            and metadata["id"] == number
            and metadata["status"] == "completed"
            and metadata["conclusion"] == "success"
            and metadata["actor"]["login"] == "nazeeh111"
            and metadata["event"] == "workflow_dispatch"
            and metadata["head_branch"] == "main"
            and policy_run["updated_at"]
            < metadata["created_at"]
            == marker["created"]
            == manifest["created_at"]
            and marker["finished"] == metadata["updated_at"] == manifest["updated_at"],
            "job chronology",
        )


def census():
    chronology()
    desc, history, training, issued, pre = issue()
    index = load("index")
    result = load("results")
    proofs = load("proofs")
    check(
        result["proofs_sha256"] == identity(DATA / "proofs.json") == PUBLISHED_PROOFS
        and result["evidence_sha256"]
        == proofs["evidence_sha256"]
        == identity(DATA / "index.json")
        == PUBLISHED_INDEX,
        "derived record",
    )
    check(
        all(x["approved"] is x["physical"] is False for x in (result, index, proofs)),
        "evidence label",
    )
    for k in ("map", *K):
        for n, h in index["runs"][k].items():
            check(identity(DATA / n) == h, "stale receipt")
    layouts = [read_stage(k) for k in K]
    calls = {k: [] for k in SELECTIONS}
    test = []
    missed = set()
    decisions = []
    random_sum = Fraction()
    for task in desc:
        table = {}
        invalid = set()
        for m in M:
            values = []
            for i, context in enumerate(K):
                name = task + "_" + m
                row = layouts[i][name]
                check(
                    row["presentation"]
                    == pre[name]["identities"][context.split("-")[0]],
                    "changed input",
                )
                value = period(row)
                if value is None:
                    invalid.add(m + "/" + context)
                values.append(value)
            table[m] = values
        if invalid:
            check(set(proofs["excluded"][task]) == invalid, "missing diagnostic")
            missed.add(task)
            continue
        answer = proofs["proofs"][task]
        check(
            answer["optimum"] == min(max(z) for z in table.values()), "census minimum"
        )
        check(
            len(blind(answer["witness"])) == 8
            and all(table[m][j] == v for m, j, v in answer["witness"]["trace"]),
            "incorrect witness",
        )
        for k in SELECTIONS:
            proof = answer["formal"][k]
            verify_query(k, proof, desc[task], history, issued["fixed"], table)
            calls[k].append(len(proof["trace"]))
        test.append({m: (desc[task][m][0], table[m]) for m in M})
        expected = Fraction(4)
        current = None
        for m in issued["selected"][task]["visit"]:
            if current is not None:
                expected += Fraction(
                    sum(
                        next(
                            (
                                j + 1
                                for j, k in enumerate(order)
                                if table[m][k] >= current
                            ),
                            4,
                        )
                        for order in itertools.permutations(range(4))
                    ),
                    24,
                )
            current = min(current or LIMIT, max(table[m]))
        check(expected == Fraction(answer["random"]), "uniform schedule")
        random_sum += expected
        menu = issued["selected"][task]
        labels = {**{m: m for m in M}, **menu["pick"], **menu["pairs"]}
        regrets = {
            k: 100 * (Fraction(max(table[m]), answer["optimum"]) - 1)
            for k, m in labels.items()
        }
        check(
            {k: Fraction(x) for k, x in answer["excess_percent"].items()} == regrets,
            "loss",
        )
        decisions.append(regrets)
    check(
        set(result["withheld"]) == missed
        and set(proofs["proofs"]) == set(desc) - missed
        and result["eligible"] == len(test)
        and (result["census"] is None) == bool(missed),
        "cohort accounting",
    )
    expected = None if missed else sum(calls["adaptive"]) < sum(calls["historical"])
    check(result["hypothesis_met"] is expected, "wrong decision")
    if not test:
        return {}
    summary = result["diagnostic"] if missed else result["census"]
    for k, vs in calls.items():
        check(
            sum(vs) == summary["policies"][k]["total"]
            and Counter(vs)
            == {int(i): n for i, n in summary["policies"][k]["histogram"].items()},
            "call count",
        )
        if k != "adaptive":
            differences(
                [y - x for x, y in zip(vs, calls["adaptive"], strict=True)],
                summary["contrasts"][k],
            )
    held = costs(test)
    per_method = [
        [held[m][i] for i, x in enumerate(training[m]) if x == min(training[m])]
        for m in M
    ]
    tie_set = Counter(
        sum(row) + 4 * len(test) for row in itertools.product(*per_method)
    )
    meta = summary["fixed"]
    check(
        tie_set == {int(k): v for k, v in meta["tied_totals"].items()}
        and held == meta["test_costs"]
        and training == meta["train_costs"]
        and meta["test_hindsight_total"]
        == 4 * len(test) + sum(min(a) for a in held.values()),
        "order sensitivities",
    )
    check(
        random_sum / len(test) == Fraction(summary["random"]["mean"]),
        "random comparator",
    )
    for k, row in summary["excess_percent"].items():
        values = [q[k] for q in decisions]
        check(
            Fraction(row["mean"]) == sum(values) / len(values)
            and Fraction(row["maximum"]) == max(values)
            and row["optima"] == values.count(0),
            "cost understatement",
        )
    print(
        len(test),
        "verified outcomes.",
        sum(tie_set.values()),
        "fitted tie resolutions.",
        expected,
        "primary outcome.",
    )
    return proofs["proofs"]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument(
        "--proof",
        type=Path,
        help="check just one extracted trace, independent of the census",
    )
    cli.add_argument(
        "--against-census",
        action="store_true",
        help="also replay the census and match a downloaded proof to its original task and ordered observations",
    )
    a = cli.parse_args()
    if a.against_census and not a.proof:
        cli.error("--against-census requires --proof")
    if a.proof:
        try:
            supplied = decode_proof(a.proof.read_bytes())
            size = len(blind(supplied))
            if a.against_census:
                cost = match_export(supplied, census())
                print(
                    size,
                    "observations match the published",
                    supplied["task"],
                    supplied["strategy"],
                    "trace and prove the optimum. Full trace length",
                    cost,
                    "· simulated periods only · no fabrication approval",
                )
            else:
                print(
                    size,
                    "observations prove the claimed optimum, conditional on authenticity and eligibility",
                )
        except (ValueError, OSError, RecursionError) as error:
            cli.error(str(error))
    elif a.prepare:
        issue()
    else:
        census()
