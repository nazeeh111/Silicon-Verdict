"""Second calculation of the SV3 test. Only the Python standard library is used.

Recover rotation scores from token streams, solve the training problem by
Cholesky factorization with 50 decimal digits, and score integer route periods.
No EDA or model invocation. No import of the registered implementation.
"""
from collections import Counter, defaultdict
from decimal import Decimal as D, localcontext
import csv
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = HERE / "records"
METHODS = ("direct", "binary", "signed", "skew")
FEATURES = ("ticks", "depth", "gates", "lut", "carry")
SEEDS = ("seed_11_ps", "seed_29_ps", "seed_47_ps")
FROZEN = "d01519565594582534ae5f856179fa33051182f0"
SEAL = "579522465bcea680ba74116f264a26bc09b056e45daa3218daa9989cb8415f1e"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def read_json(file):
    return json.loads(file.read_text(), parse_float=D)


def rows(file):
    with file.open(newline="") as f:
        return list(csv.DictReader(f))


def receipts():
    old = read_json(DATA / "preparation.json")
    new = read_json(DATA / "evaluation.json")
    files = ["features.csv", "routes.csv", "decisions.csv", "pairs.csv", "summary.json"]
    for m, run, rev, expected in (
        (old, 49012884736, "1435887e5ef3333389ba4d876ffe76a9428b0fd3", files[:1]),
        (new, 49031453483, FROZEN, files),
    ):
        check(m["html_url"] == f"https://github.com/nazeeh111/Silicon-Verdict/actions/runs/{run}"
              and m["head_sha"] == rev and m["conclusion"] == "success"
              and m["run_attempt"] == 1 and m["path"] == ".github/workflows/reproduce.yml", "run identity")
        check(m["files"] == {"audit/recoding/data/" + f: digest(DATA / f) for f in expected},
              "altered build output")
    check(old["updated_at"] < new["created_at"], "run order")
    check(digest(DATA / "lock.json") == SEAL, "unrecognized forecast")
    plan = read_json(DATA / "lock.json")
    check(plan["features_sha256"] == digest(DATA / "features.csv")
          and plan["model_sha256"] == digest(HERE / "choices.json")
          and tuple(plan["features"]) == FEATURES, "before routing")
    for filename, value in plan["inputs"].items():
        check(digest(ROOT / filename) == value, "formula or calibration data changed")
    return plan


def group(files):
    groups = defaultdict(dict)
    for file in files:
        for r in rows(file):
            g = groups[r["task"]]
            check(r["method"] not in g and r["sat"] == "pass", "duplicate or unproved")
            check(0 < int(r["route_ps"]) == sorted(int(r[k]) for k in SEEDS)[1], "route median")
            g[r["method"]] = r
    return groups


def frame():
    # Recover the disjoint population independently of the task generator.
    seen = {(3, 5), (5, 7), (3, 9), (7, 11), (11, 13), (7, 19)}
    pool = set(combinations(range(3, 32, 2), 2)) - seen
    def draw(key, n):
        return sorted(pool, key=lambda c: sha256(f"{key}|{c[0]}|{c[1]}".encode()).digest())[:n]
    prev = set(draw("sv2-frame", 24))
    pool -= prev
    test = {f"k{x:02d}x{y:02d}": (x, y) for x, y in draw("sv3-recoding", 12)}
    training = {f"k{x:02d}x{y:02d}" for x, y in prev} | {
        "add", "sub", "fir35", "fir57", "fir93", "fir117", "fir1311", "fir197"}
    return training, test


def offset(r, b):
    return D(r["depth"]).ln() - D(b["depth"]).ln()


def delta(r, b):
    return [((D(r[k])+1)/(D(b[k])+1)).ln() for k in FEATURES]


def dot(a, b):
    return sum((i*j for i, j in zip(a, b)), D(0))


def cholesky(train):
    n = len(FEATURES)
    gram = [[D(i == j) for j in range(n)] for i in range(n)]
    rhs = [D(0)] * n
    for g in train.values():
        check(len(g) == 7, "incomplete calibration")
        b = g["direct"]
        for r in g.values():
            v = delta(r, b)
            y = (D(r["route_ps"])/D(b["route_ps"])).ln() - offset(r, b)
            for j in range(n):
                rhs[j] += v[j]*y
                for k in range(n):
                    gram[j][k] += v[j]*v[k]
    L = [[D(0)] * n for _ in range(n)]
    z = []
    for i in range(n):
        for j in range(i+1):
            t = gram[i][j] - dot(L[i], L[j])
            L[i][j] = t.sqrt() if i == j else t/L[j][j]
        z.append((rhs[i]-dot(z, L[i]))/L[i][i])
    weights = [D(0)] * n
    for j in reversed(range(n)):
        weights[j] = (z[j]-dot(weights, [r[j] for r in L]))/L[j][j]
    check(max(abs(dot(gram[j], weights)-rhs[j]) for j in range(n)) < D("1e-40"),
          "unstable regression")
    return weights


def rotations(obj):
    check(len(obj["replies"]) == 4, "missing rotation")
    labels, picks = [], []
    totals = dict.fromkeys(METHODS, D(0))
    for i, r in enumerate(obj["replies"]):
        fields = r["response"].split()
        check(r["rotation"] == i and len(fields) == 9 and fields[1::2] == ["32","33","34","35"],
              "token layout")
        values = list(map(D, fields[2::2]))
        j = values.index(max(values))
        labels.append("ABCD"[j])
        picks.append(METHODS[(i+j) % 4])
        check(labels[-1] == r["top_letter"] and picks[-1] == r["pick"], "label association")
        for k, value in enumerate(values):
            m = METHODS[(i+k) % 4]
            check(value == r["logits"][m], "token score")
            totals[m] += value
    check(all(abs(totals[m]-obj["scores"][m]) < D("1e-10") for m in METHODS), "logit sum")
    selected = max(METHODS, key=totals.get)
    check(obj["chosen"] == selected and obj["stable"] == (len(set(picks)) == 1), "rotation choice")
    return selected, picks, labels


def choices(g, name, record, weights, obj):
    b = g["direct"]
    ratios = {m: round((offset(r,b)+dot(delta(r,b), weights)).exp(), 9) for m,r in g.items()}
    check(ratios == record["ratios"], "forecast ratios")
    rotated, picks, letters = rotations(obj)
    def draw(methods):
        return min(methods, key=lambda m: sha256(f"sv3-draw|{name}|{m}".encode()).digest())
    def least(key, methods=METHODS):
        return min(methods, key=lambda m: int(g[m][key]))
    sel = {m:m for m in METHODS}
    sel.update(qwen_rotated=rotated, qwen_first=picks[0], residual=min(METHODS, key=ratios.get),
               textbook=least("adders", METHODS[1:3]), draw=draw(METHODS),
               **{k:least(k) for k in ("ticks","depth","lut")})
    check(sel == record["picks"] and draw(METHODS[1:]) == record["reference_alternative"],
          "decision before routing")
    return sel, letters, len(set(picks)) == 1


def assess_pair(g, ref, row):
    a, b = row["first"], row["second"]
    test = a == "direct" and b == ref
    check(row["reference_draw"] == str(int(test)), "reference flag")
    diff = {}
    for k in ("ticks","depth","route_ps",*SEEDS):
        d = int(g[a][k])-int(g[b][k])
        check(d == int(row["delta_"+k]), "pair delta")
        diff[k] = (d > 0) - (d < 0)
    signs = {diff[k] for k in SEEDS}
    changes = {-1, 1} <= signs
    same = g[a]["cone_sha256"] == g[b]["cone_sha256"]
    check(int(row["opposite_seed_signs"]) == changes and int(row["same_cone"]) == same,
          "seed or cone classification")
    for source, dest in (("ticks","depth"),("ticks","route"),("depth","route")):
        order = diff[source] * diff["route_ps" if dest == "route" else dest]
        check(row[source+"_"+dest] == {1:"retained",0:"tie",-1:"reversal"}[order], "ordering")
    return changes, same


def statistics(losses, summary, switches):
    rng = random.Random(303)
    # Use integer counts of occurrences for all paired bootstrap contrasts.
    frequencies = []
    for _ in range(10000):
        sample = Counter(rng.randrange(12) for _ in range(12))
        frequencies.append([sample[i] for i in range(12)])
    for name, values in losses.items():
        s = summary["selectors"][name]
        check(len(values) == 12 and sum(v == 0 for v in values) == s["best"]
              and switches[name] == s["switched"], "best or switched count")
        d = [v-b for v,b in zip(values, losses["direct"])]
        check(round(sum(values)/12, 6) == s["mean_regret_pct"]
              and round(max(values), 6) == s["worst_regret_pct"]
              and round(sum(d)/12, 6) == s["mean_difference_pp"], "decision cost")
        leave = sorted(round((sum(d)-v)/11, 6) for v in d)
        check([leave[0],leave[-1]] == s["leave_one_out_pp"], "jackknife range")
        # Exact ratios up to the stated 50-digit precision. The registered
        # implementation rounds individual fractional regrets to 12 digits.
        boot = sorted(dot(d, w)/12 for w in frequencies)
        check(max(abs(boot[i]-v) for i,v in zip((249,9749),s["bootstrap_95_pp"])) < D("5.01e-7"),
              "bootstrap interval")


def audit():
    plan = receipts()
    training, test = frame()
    train = group([ROOT/"data"/f for f in ("linux-x64/train.csv","linux-x64/test.csv","transfer/routes.csv")])
    probe = group([DATA/"routes.csv"])
    check(training == set(train) and list(test) == list(probe)
          and set(test) == set(plan["tasks"]), "sample or order")
    model = read_json(HERE / "choices.json")
    summary = read_json(DATA / "summary.json")
    check(plan["device_tested"] is model["device_tested"] is summary["device_tested"] is False
          and summary["evidence"] == "fpga_routing_estimate"
          and summary["lock_sha256"] == SEAL, "evidence type")
    weights = cholesky(train)
    check([round(w,12) for w in weights] == plan["weights"], "regression weights")
    pairs = rows(DATA / "pairs.csv")
    decisions = rows(DATA / "decisions.csv")
    check(len(pairs) == 72 and len(decisions) == 144, "missing or extra decisions")
    switches, letters = Counter(), Counter()
    losses = defaultdict(list)
    stable = changes = same = 0
    for task, (x,y) in test.items():
        g = probe[task]
        record = plan["tasks"][task]
        check((x,y) == (record["x"], record["y"]) and tuple(g) == METHODS, "coefficients or methods")
        sel, tokens, unanimous = choices(g, task, record, weights, model["tasks"][task])
        letters.update(tokens)
        stable += unanimous
        best = min(int(r["route_ps"]) for r in g.values())
        outcomes = [r for r in decisions if r["task"] == task]
        check(len(outcomes) == len(sel) and {r["rule"] for r in outcomes} == set(sel), "rule set")
        for r in outcomes:
            rule = r["rule"]
            m = sel[rule]
            time = int(g[m]["route_ps"])
            loss = D(time-best)/best
            check(r["method"] == m and time == int(r["period_ps"]) and best == int(r["best_ps"])
                  and abs(loss-D(r["regret"])) < D("5.01e-13"), "individual regret")
            losses[rule].append(loss*100)
            switches[rule] += m != "direct"
        block = [p for p in pairs if p["task"] == task]
        check([(p["first"],p["second"]) for p in block] == list(combinations(METHODS,2)), "pair set")
        for row in block:
            flip, equal = assess_pair(g, record["reference_alternative"], row)
            changes += flip
            same += equal
    statistics(losses, summary, switches)
    check(letters == Counter(summary["top_letters"]) and stable == summary["model_choices_stable"]
          and changes == summary["opposite_seed_signs"] and same == summary["same_mapped_cone"],
          "aggregate counts")
    for key in ("all_pairs","reference_pairs"):
        for k, counts in summary[key].items():
            check(Counter(counts) == Counter(r[k] for r in pairs
                  if key == "all_pairs" or r["reference_draw"] == "1"), "comparison census")
    print("Verified 192 training contrasts, 48 token vectors, 144 forecasts and decisions, "
          "72 pairs, 12 paired intervals. FPGA estimates only.")


if __name__ == "__main__":
    with localcontext() as ctx:
        ctx.prec = 50
        audit()
