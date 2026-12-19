"""Compare frozen choices on all words of the fresh shifted layouts."""

import argparse
import csv
import gzip
import io
import subprocess
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path

from manufacturing.records import digest, formatted, require

from .. import audit, forms
from ..paired import bounds as b
from ..paired import limits, run
from . import gateproof, receipt
from . import geometry as g

# The earlier single-layout evaluator has a 2048-pin limit. Here the two
# panels need more pins and a larger accumulator headroom. Keep the frozen
# interval engine and pack rational input coefficients at a smaller scale.
SCALE = 50_000
UNIT = SCALE * 10**9
CANDIDATES = ("west", "east")
RULES = ("printed", "west", "east", *forms.NAMES[:-1], "midpoint", "seven", "full")
PREFIX = (
    "word",
    "A",
    "B",
    "product",
    "filter",
    "moving",
    "full_sign",
    "diagonal_sign",
    "certificates",
)
HEADER = (
    *PREFIX,
    *RULES,
    *(
        f"{k}_{score}_{end}"
        for k in CANDIDATES
        for score in forms.NAMES
        for end in ("lo", "hi")
    ),
)


def compute(exe, stim, values):
    # Encode up to 11 interval polynomials in the existing signed product format.
    require(0 < len(values) <= len(run.SCORES), "unsupported number of polynomials")
    names = list(values)
    maps = {}
    for k, tag in enumerate(run.SCORES):
        h = values[names[k]] if k < len(names) else {}
        maps[tag] = {
            ij: (Q(l * SCALE, run.SCALE), Q(r * SCALE, run.SCALE))
            for ij, (l, r) in h.items()
        }
    inp, norms = run.pack(maps, stim)
    raw = subprocess.check_output([exe], input=inp, timeout=7200)
    require(len(raw) == 65536 * run.ROW.size, "incomplete responses")
    meta = {
        "columns": names,
        "input": digest(inp),
        "digest": digest(raw),
        "units_per_fF": UNIT,
        "term_counts": {k: len(x) for k, x in values.items()},
        "abs_limits": norms[: len(names)],
    }
    return meta, raw


def matrices(record):
    a, c = (record["cases"][n]["model"] for n in CANDIDATES)
    # An incompatible K, absent anchor or labeling mismatch prohibits pairing.
    error = None
    pair = None
    stats = None
    try:
        x, y = b.Network(a), b.Network(c)
        b.match(x, y)
    except ValueError as e:
        error = str(e)
        require(
            error in ("mismatched graphs", "star with no anchor"),
            "unexpected structural check",
        )
    else:
        pair, stats = b.screen(x, y)
    original = [forms.derive(z) for z in (a, c)]
    if pair is not None:
        delta = b.exact_delta(x, y)
        b.check_forms(*original, pair, delta)
        pair["exact"] = delta
    return original, pair, stats, error


def pair_bounds(row, result):
    """Intersect comparison estimates. Return None for unsupported screens."""
    p, q = row
    lo, hi = forms.NAMES.index("lower"), forms.NAMES.index("upper")
    separate = p[lo][0] - q[hi][1], p[hi][1] - q[lo][0]
    require(separate[0] <= separate[1], "invalid separate bounds")
    if result is None:
        return {"original": separate, **{k: None for k in run.STAGES[1:]}}
    answer = {
        "original": separate,
        "cancel": b.refine(separate, (result["floor"][0], result["ceiling"][1])),
    }
    one = two = answer["cancel"]
    for t in b.STEPS:
        w = f"single-{t}"
        z = f"paired-{t}"
        one = answer[w] = b.refine(one, result[w])
        two = answer[z] = b.refine(two, b.refine(one, result[z]))
    answer["exact"] = result["exact"]
    return answer


def signed_order(x, y, resolve):
    if x[1] < y[0]:
        return -1
    if y[1] < x[0]:
        return 1
    if x[0] == x[1] == y[0] == y[1]:
        return 0
    a, z = resolve()
    require(x[0] <= a <= x[1] and y[0] <= z <= y[1], "unbounded exact value")
    return (a > z) - (a < z)


def switches(word):
    a = word % 256
    b0 = word // 256
    return ((a * b0) ^ 53257, (37 * a + 45 * b0) % 256)


class Lookup:
    def __init__(self, signals, models):
        self.signals = list(signals.values())
        self.models = models
        self.calls = Counter()

    def point(self, n, key):
        self.calls[key] += 1
        x = [((a >> n) & 1) - ((p >> n) & 1) for p, a in self.signals]

        def exact(table):
            def get(k):
                return forms.evaluate(table[k], x) * SCALE

            if key in ("midpoint", "seven"):
                m = 8 if key == "midpoint" else 7
                return (16 - m) * get("lower") + m * get("upper")
            return get(key)

        return [exact(t) for t in self.models]


def policy(word, row, fixed, lookup):
    cols = {
        s: list(v) for s, v in zip(forms.NAMES, zip(*row, strict=True), strict=True)
    }
    for k, m in (("midpoint", 8), ("seven", 7)):
        cols[k] = audit.blend(cols["lower"], cols["upper"], m)
    signs = {}
    for key, pair in cols.items():
        signs[key] = signed_order(*pair, lambda key=key: lookup.point(word, key))
    choices = {
        "printed": fixed,
        "west": 0,
        "east": 1,
        **{k: int(v > 0) for k, v in signs.items()},
    }
    return choices, signs


class Frame:
    def __init__(self):
        self.controls = 0
        self.n = 0
        self.counts = Counter()
        self.signs = Counter()
        self.methods = {
            k: {
                "ties": 0,
                "wrong": 0,
                "cost": [0, 0],
                "maximum": [0, 0],
                "first_high_lower": None,
            }
            for k in RULES
        }
        self.sums = [[0, 0], [0, 0]]
        self.tolerance = {u: [0, 0] for u in limits.PPB}
        self.certified = Counter()
        self.special = {}
        self.radii = []

    def add(self, w, moving, choices, signs, final, ranges):
        self.n += 1
        fs, ds = signs["full"], signs["diagonal"]
        if moving:
            self.signs[f"{ds:+d}/{fs:+d}"] += 1
            self.counts["moving"] += 1
            self.counts["ties"] += fs == 0
            self.counts["reversed"] += fs * ds == -1
        else:
            self.controls += 1
            require(
                not fs and not ds and not any(lo or hi for lo, hi in final),
                "unchanged control",
            )
        if fs:
            self.counts[CANDIDATES[choices["full"]]] += 1
        if fs and max(lo for lo, hi in final) > min(hi for lo, hi in final):
            _, box = limits.ordered(final)
            self.radii.append(limits.radius(box))
            for u in limits.PPB:
                a, z = limits.counts(box, u)
                self.tolerance[u][0] += a
                self.tolerance[u][1] += z
        elif fs:
            # In the exact fallback branch, a strict difference smaller
            # than the rounding enclosure may have zero certified tolerance.
            a, z = choices["full"], 1 - choices["full"]
            box = (final[a][0], final[a][1], final[z][0], final[z][1])
            self.radii.append((0, limits.radius(box)[1]))
            for u in limits.PPB:
                self.tolerance[u][1] += limits.counts(box, u)[1]
        for i, (l, h) in enumerate(final):
            self.sums[i][0] += l
            self.sums[i][1] += h
        for rule, j in choices.items():
            data = self.methods[rule]
            data["ties"] += int(rule in signs and signs[rule] == 0)
            wrong = fs != 0 and j != choices["full"]
            if wrong:
                data["wrong"] += 1
                l = max(0, final[j][0] - final[1 - j][1])
                h = final[j][1] - final[1 - j][0]
                require(0 <= l <= h, "regret")
                data["cost"][0] += l
                data["cost"][1] += h
                if l > data["maximum"][0] or data["first_high_lower"] is None:
                    data["first_high_lower"] = w
                data["maximum"][0] = max(l, data["maximum"][0])
                data["maximum"][1] = max(h, data["maximum"][1])
        full = final[0][0] - final[1][1], final[0][1] - final[1][0]
        flags = []
        for k in run.STAGES:
            value = ranges[k]
            if value is None:
                flags.append(".")
                continue
            b.refine(value, full)
            s = run.get_sign(value)
            require(s in (0, fs), "false certificate")
            self.certified[k] += s != 0
            flags.append("0" if s == 0 else "W" if s < 0 else "E")
        for tag, found in (
            ("reversal", ds * fs == -1),
            ("miss", fs and choices["midpoint"] != choices["full"]),
            (
                "unresolved",
                moving and flags[run.STAGES.index("paired-4")] in (".", "0"),
            ),
            ("comparison", moving and flags[0] == "0" and flags[-2] in ("W", "E")),
        ):
            if found and tag not in self.special:
                self.special[tag] = w
        return "".join(flags)

    def result(self):
        n = self.counts["moving"]
        require(
            self.n == n + self.controls == 65536
            and n > 0
            and sum(self.signs.values()) == n,
            "census",
        )
        # Moving ties have radius zero for uniqueness.
        values = self.radii + [(0, 0)] * self.counts["ties"]
        require(len(values) == n, "missing tolerance")
        low, high = (sorted(a[i] for a in values) for i in range(2))

        def prefer(x, y):
            if x[1] < y[0]:
                return "west"
            if y[1] < x[0]:
                return "east"
            return "tie" if x[0] == x[1] == y[0] == y[1] else "unresolved"

        constant = prefer(*self.sums)
        radius = None
        if constant in CANDIDATES:
            _, box = limits.ordered(self.sums)
            radius = limits.radius(box)
        return {
            "n": self.n,
            "controls": self.controls,
            "frame": dict(self.counts),
            "diagonal_vs_full": dict(self.signs),
            "policies": self.methods,
            "certificates": {k: self.certified[k] for k in run.STAGES},
            "false_certificates": 0,
            "sums": self.sums,
            "uniform": constant,
            "minimax": prefer(*(self.methods[k]["maximum"] for k in CANDIDATES)),
            "fixed_radius": radius,
            "examples": self.special,
            "strict_winners_at_ppb": self.tolerance,
            "moving_radius_ranks": {
                str(r): [low[r - 1], high[r - 1]]
                for r in (1, (n + 19) // 20, (n + 1) // 2)
            },
            "forecasts": {
                "reversal": self.counts["reversed"] > 0,
                "paired_95": 100 * self.certified["paired-4"] >= 95 * n,
                "midpoint_per_mille": 1000 * self.methods["midpoint"]["wrong"] <= n,
            },
        }


def parse_labels(record):
    keys = [record["cases"][name]["printed_total"] for name in CANDIDATES]
    require(all(type(v) is int and v > 0 for v in keys), "printed quantities")
    return int(keys[1] < keys[0]), keys[0] == keys[1]


def evaluate(mode, folder):
    record = receipt.model(mode)
    signals, probes = gateproof.verify(gateproof.read(), mode, False, transposed=False)
    require(
        record["response"] == gateproof.gates.key(signals)
        and record["pins"] == digest(formatted(probes))
        and all(
            sorted(record["cases"][c]["model"]["sources"]) == sorted(signals)
            for c in CANDIDATES
        ),
        "different launch or graph",
    )
    print("MATRICES", mode, record["active"], flush=True)
    reference, pair, stats, error = matrices(record)
    print("STRUCTURE", mode, stats, error, flush=True)
    engine = run.executable(folder)
    full = []
    meta = {}
    for key, models in zip(CANDIDATES, reference, strict=True):
        require(tuple(models) == forms.NAMES, "model names")
        pack = {s: {ij: (v, v) for ij, v in row.items()} for s, row in models.items()}
        meta[key], raw = compute(engine, signals, pack)
        run.protect(folder / (mode + "-" + key + ".bin"), raw)
        full.append(raw)
        print("SCORED", mode, key, meta[key]["digest"], flush=True)
    twin = None
    if pair is not None:
        meta["paired"], twin = compute(engine, signals, pair)
        run.protect(folder / (mode + "-paired.bin"), twin)
    compare = Lookup(signals, reference)
    summary = Frame()
    output = io.StringIO()
    table = csv.writer(output, lineterminator="\n")
    table.writerow(HEADER)
    fixed, printed_tie = parse_labels(record)
    m = len(forms.NAMES)
    for w in range(65536):
        dest, state = switches(w)
        moving = dest != w or state != w // 256
        row = []
        for side in full:
            rc = run.ROW.unpack_from(side, run.ROW.size * w)
            require(
                not any(rc[m * 2 :])
                and all(0 <= l <= h for l, h in zip(rc[0::2], rc[1::2], strict=True))
                and bool(rc[2 * m - 1]) == moving,
                "inconsistent control",
            )
            row.append(list(zip(rc[: m * 2 : 2], rc[1 : m * 2 : 2], strict=True)))
        pair_result = (
            run.unpack(run.ROW.unpack_from(twin, run.ROW.size * w))
            if twin is not None
            else None
        )
        intervals = pair_bounds(row, pair_result)
        choices, signs = policy(w, row, fixed, compare)
        if printed_tie:
            signs["printed"] = 0
        code = summary.add(w, moving, choices, signs, [p[-1] for p in row], intervals)
        table.writerow(
            [
                w,
                w & 255,
                w >> 8,
                dest,
                state,
                int(moving),
                signs["full"],
                signs["diagonal"],
                code,
                *(CANDIDATES[choices[key]] for key in RULES),
                *(v for s in row for box in s for v in box),
            ]
        )
    base = summary.result()
    raw = output.getvalue().encode("ascii")
    result = {
        "assignment": mode,
        "protocol": g.PIN,
        "projection": receipt.MODEL[mode],
        "source": receipt.DESIGN,
        "registration": g.REV,
        "gate_record": digest(gateproof.PROOF.read_bytes()),
        "score_unit_per_fF": UNIT,
        "radius_per_one": limits.UNIT,
        "model": "ideal simultaneous settled changes on fixed printed graphs",
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "isolated_pair_eligible": record["eligible"],
        "stage_order": run.STAGES,
        "paired_unavailable": error,
        "groups": stats,
        "methods": meta,
        "word_records_sha256": digest(raw),
        "fallbacks": dict(compare.calls),
        **base,
    }
    for key in (
        "frame",
        "certificates",
        "forecasts",
        "fallbacks",
        "uniform",
        "minimax",
    ):
        print(mode, key, result[key], flush=True)
    return result, raw


def record(mode, folder, save):
    result, raw = evaluate(mode, folder)
    report = g.HERE / mode / "result.json"
    csvfile = g.HERE / mode / "words.csv.gz"
    if save:
        require(not report.exists() and not csvfile.exists(), "output already present")
        with report.open("xb") as f:
            f.write(formatted(result))
        with csvfile.open("xb") as f:
            f.write(gzip.compress(raw, compresslevel=4, mtime=0))
    require(
        report.read_bytes() == formatted(result)
        and gzip.decompress(csvfile.read_bytes()) == raw,
        "comparison drift",
    )
    print(mode, digest(report.read_bytes()), "HOLD", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=g.LAYOUTS)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--record", action="store_true")
    opt = p.parse_args()
    record(opt.mode, opt.out, opt.record)
