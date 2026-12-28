"""A small prospective signed-filter contest. Python 3.11+, Yosys and ABC."""

import argparse
import csv
import json
import os
import subprocess
from fractions import Fraction
from functools import cache
from hashlib import sha256
from io import StringIO
from itertools import combinations, product
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
METHODS = ("infer", "digits", "share")
NREF = 8
SAMPLES = 1 << 12
MASK = (1 << SAMPLES) - 1


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(data):
    return sha256(data.encode("ascii")).hexdigest()


def tasks():
    """Sample triples independently of their signs. No repeated magnitudes."""

    def order(t):
        return digest("sv-dsp-1/" + ",".join(map(str, t)))

    pool = combinations(range(9, 32, 2), 3)
    for i, (a, b, c) in enumerate(sorted(pool, key=order)[: 2 * NREF]):
        yield f"t{i:02}", (a, b if i % 2 == 0 else -b, c if i % 4 < 2 else -c)


@cache
def digits(n):
    """Nonadjacent signed binary digits as (sign, bit) pairs."""
    out = []
    x = abs(n)
    k = 0
    while x:
        d = 2 - x % 4 if x & 1 else 0
        if d:
            out.append((d if n > 0 else -d, k))
        x = (x - d) // 2
        k += 1
    return tuple(out)


def split(taps):
    """Take a common multiple of a signed subset of the samples."""

    def options():
        for active in product((0, 1), repeat=3):
            if sum(active) < 2:
                continue
            signs = tuple(bit if t > 0 else -bit for t, bit in zip(taps, active))
            for w in range(3, 32):
                if len(digits(w)) < 2:
                    continue
                residue = tuple(t - w * s for t, s in zip(taps, signs))
                adds = (
                    sum(active)
                    - 2
                    + len(digits(w))
                    + sum(len(digits(r)) for r in residue)
                )
                yield (adds, sum(map(abs, residue)), w, signs, residue)

    return min(options())[2:]


def expression(terms):
    parts = []
    for sign, value in terms:
        if sign:
            op = "-" if sign < 0 else ("+" if parts else "")
            parts.append(op + value)
    return " ".join(parts)


def design(taps, method):
    lines = ["module filter(input [11:0] x, output signed [10:0] y);"]
    for j in range(3):
        lines.append(f"wire signed [10:0] x{j} = $signed(x[{4 * j + 3}:{4 * j}]);")
    factors = dict(zip(("x0", "x1", "x2"), taps))
    if method == "share":
        w, signs, residue = split(taps)
        inner = expression(zip(signs, factors))
        lines.append(f"wire signed [10:0] p = {inner};")
        factors = dict(zip(factors, residue))
        factors["p"] = w
    if method == "infer":
        rhs = expression(
            (t, f"({name} * 11'sd{abs(t)})") for name, t in factors.items()
        )
    else:
        require(method in METHODS, method)
        rhs = expression(
            (sign, f"({name} <<< {bit})")
            for name, n in factors.items()
            for sign, bit in digits(n)
        )
    return "\n".join([*lines, f"assign y = {rhs};", "endmodule", ""])


def miter(taps):
    # Use full output precision and write negative factors directly.
    terms = [f"($signed(x[{4 * j + 3}:{4 * j}]) * ({n}))" for j, n in enumerate(taps)]
    return f"""module proof(input [11:0] x, output bad);
wire signed [10:0] y;
filter dut(x, y);
wire signed [10:0] gold = {" + ".join(terms)};
assign bad = y != gold;
endmodule
"""


def yosys(directory, commands):
    proc = subprocess.run(
        ["yosys", "-Q", "-T", "-p", commands],
        cwd=directory,
        env={**os.environ, "TMPDIR": "."},
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=60,
        check=False,
    )
    if proc.returncode:
        raise RuntimeError(proc.stdout[-1500:])
    return proc.stdout


def prove(directory, taps, rtl, negative=False):
    (directory / "proof.v").write_text(rtl + miter(taps))
    mode = "-falsify" if negative else "-verify"
    log = yosys(
        directory,
        "read_verilog proof.v; prep -top proof -flatten; "
        f"check -assert; sat {mode} -prove bad 0 -show x",
    )
    mark = "model found: FAIL!" if negative else "no model found: SUCCESS!"
    require(mark in log, "missing SAT result")


@cache
def truth(taps):
    """One bit per input word, with the least significant nibble arriving first."""
    columns = [bytearray(SAMPLES // 8) for _ in range(11)]
    for word in range(SAMPLES):
        y = sum(t * (((word >> (4 * j)) & 15) ^ 8) - t * 8 for j, t in enumerate(taps))
        require(-1024 <= y <= 1023, "output overflow")
        for j, b in enumerate(columns):
            b[word // 8] |= ((y >> j) & 1) << (word % 8)
    return tuple(int.from_bytes(b, "little") for b in columns)


@cache
def input_column(j):
    return sum(((x >> j) & 1) << x for x in range(SAMPLES))


def inspect(top, taps, width):
    """Evaluate the actual LUT truth tables on the entire input domain."""
    ports = top["ports"]
    x, y = (ports[n]["bits"] for n in ("x", "y"))
    require(
        set(ports) == {"x", "y"} and len(x) == len(set(x)) == 12 and len(y) == 11,
        "interface",
    )
    require(
        ports["x"]["direction"] == "input" and ports["y"]["direction"] == "output",
        "directions",
    )
    values = {k: (0, input_column(j)) for j, k in enumerate(x)}
    values.update({"0": (0, 0), "1": (0, MASK)})
    nodes = {}
    for cell in top["cells"].values():
        pins = cell["connections"]
        args = pins["A"]
        (out,) = pins["Y"]
        table = cell["parameters"]["LUT"]
        require(
            cell["type"] == "$lut"
            and 1 <= len(args) <= width
            and len(table) == 1 << len(args)
            and set(table) <= {"0", "1"},
            "unsupported cell",
        )
        require(type(out) is int and out not in nodes and out not in values, "driver")
        nodes[out] = args, int(table, 2)

    def visit(bit):
        if bit not in values:
            inputs, lut = nodes[bit]
            levels, columns = zip(*(visit(k) for k in inputs))
            entries = [MASK if (lut >> i) & 1 else 0 for i in range(1 << len(columns))]
            for col in columns:
                entries = [
                    (a & ~col) | (b & col) for a, b in zip(entries[::2], entries[1::2])
                ]
            values[bit] = max(levels) + 1, entries[0]
        return values[bit]

    depths, outputs = zip(*(visit(k) for k in y))
    require(outputs == truth(taps), "mapped mismatch")
    require(len(values) == 14 + len(nodes), "unreachable LUTs")
    return len(nodes), max(depths), digest(repr((x, y, sorted(nodes.items()))))


def mapping(directory, taps, rtl, width):
    (directory / "filter.v").write_text(rtl)
    yosys(
        directory,
        "read_verilog filter.v; synth -top filter -flatten -noabc; "
        f"abc -lut {width}; clean -purge; check -assert; write_json net.json",
    )
    top = json.loads((directory / "net.json").read_text())["modules"]["filter"]
    return inspect(top, taps, width)


def render(rows):
    f = StringIO()
    writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return f.getvalue()


def measure(width):
    rows = []
    with TemporaryDirectory(dir=ROOT) as tmp:
        d = Path(tmp)
        if width == 4:
            control = (7, -5, 19)
            wrong = design(control, "share").replace(
                "assign y = ", "assign y = 11'sd1 + "
            )
            prove(d, control, wrong, True)
        for task, taps in tasks():
            print(task, *taps, flush=True)
            for method in METHODS:
                rtl = design(taps, method)
                if width == 4:
                    prove(d, taps, rtl)
                count, levels, graph = mapping(d, taps, rtl, width)
                rows.append(
                    {
                        "task": task,
                        "a": taps[0],
                        "b": taps[1],
                        "c": taps[2],
                        "method": method,
                        "source_sha256": digest(rtl),
                        "map_sha256": graph,
                        "luts": count,
                        "levels": levels,
                        "cost": count * levels,
                    }
                )
    return rows


def read_rows(file):
    rows = list(csv.DictReader(StringIO((ROOT / file).read_text())))
    expected = [(task, taps, method) for task, taps in tasks() for method in METHODS]
    require(len(rows) == len(expected), "missing or extra maps")
    result = {}
    for row, (task, taps, method) in zip(rows, expected):
        require(
            (row["task"], tuple(int(row[k]) for k in "abc"), row["method"])
            == (task, taps, method),
            "map order or identity",
        )
        require(row["source_sha256"] == digest(design(taps, method)), "source drift")
        graph = row["map_sha256"]
        require(
            len(graph) == 64 and set(graph) <= set("0123456789abcdef"), "map digest"
        )
        count, levels, cost = (int(row[k]) for k in ("luts", "levels", "cost"))
        require(0 < levels <= count and cost == count * levels, "invalid costs")
        result.setdefault(task, {})[method] = (count, levels, cost)
    return result


def choices(four):
    rows = []
    for i, (task, taps) in enumerate(tasks()):
        m = four[task]
        w, s, r = split(taps)

        def cheapest(k, m=m):
            return m[k][2]

        rows.append(
            {
                "task": task,
                "group": "reference" if i < NREF else "challenge pool",
                "a": taps[0],
                "b": taps[1],
                "c": taps[2],
                "weight": w,
                "preadd": expression(zip(s, ("x0", "x1", "x2"))),
                "remainder": " ".join(map(str, r)),
                "count": min(METHODS, key=lambda k: m[k][:2]),
                "depth": min(METHODS, key=lambda k: m[k][1::-1]),
                "conventional": min(METHODS[:2], key=cheapest),
                "expanded": min(METHODS, key=cheapest),
            }
        )
    return rows


def direction(n):
    return (n > 0) - (n < 0)


def score(four, six):
    rows = []
    pairs = []
    for pick in choices(four):
        task = pick["task"]
        costs = {k: v[2] for k, v in six[task].items()}
        best = min(costs.values())
        row = {
            "task": task,
            "group": pick["group"],
            "best": best,
            "winners": " ".join(k for k in METHODS if costs[k] == best),
        }
        for rule in ("conventional", "expanded", "count", "depth"):
            row[rule] = costs[pick[rule]] - best
        row["gain"] = row["conventional"] - row["expanded"]
        row["share_vs_best_control"] = costs["share"] - min(
            costs["infer"], costs["digits"]
        )
        rows.append(row)
        for a, b in combinations(METHODS, 2):
            dc, dl, dp = (x - y for x, y in zip(four[task][a], four[task][b]))
            actual = costs[a] - costs[b]
            group = (
                "reference"
                if pick["group"] == "reference"
                else ("disagreement" if dc * dl < 0 else "other")
            )
            outcome = (
                "predictor tie"
                if not dp
                else "outcome tie"
                if not actual
                else "reversed"
                if dp * actual < 0
                else "preserved"
            )
            pairs.append(
                {
                    "task": task,
                    "left": a,
                    "right": b,
                    "group": group,
                    "count_delta": dc,
                    "depth_delta": dl,
                    "product_delta": dp,
                    "held_out_delta": actual,
                    "order": outcome,
                }
            )
    return rows, pairs


def report(rows, pairs):
    for group in ("reference", "challenge pool", "all"):
        batch = [r for r in rows if r["group"] == group or group == "all"]
        print(group, len(batch), "filters")
        for rule in ("conventional", "expanded", "count", "depth"):
            regret = [Fraction(100 * r[rule], r["best"]) for r in batch]
            print(
                rule,
                f"mean {float(sum(regret) / len(batch)):.4f}%",
                "hits",
                regret.count(0),
            )
        change = [Fraction(100 * r["gain"], r["best"]) for r in batch]
        dropped = [(sum(change) - d) / (len(change) - 1) for d in change]
        print(
            "gain, percentage points",
            float(sum(change) / len(change)),
            "leave-one-out range",
            float(min(dropped)),
            float(max(dropped)),
        )
        for field in ("gain", "share_vs_best_control"):
            print(
                field,
                "negative/zero/positive",
                [sum(direction(r[field]) == s for r in batch) for s in (-1, 0, 1)],
            )
    for group in ("reference", "disagreement", "other"):
        batch = [r for r in pairs if r["group"] == group]
        print(
            group,
            len(batch),
            "pairs",
            {
                label: sum(r["order"] == label for r in batch)
                for label in ("reversed", "preserved", "predictor tie", "outcome tie")
            },
        )


def record(file, data, create=False):
    path = ROOT / file
    if create and not path.exists():
        with path.open("x") as f:
            f.write(data)
    require(path.read_text() == data, f"record mismatch in {file}")


def confirm_revision(rev):
    require(
        len(rev) == 40 and set(rev) <= set("0123456789abcdef"),
        "full commit ID required",
    )
    for file in ["contest.py", "PLAN.md", "four.csv", "picks.csv"]:
        snapshot = subprocess.check_output(
            ["git", "show", f"{rev}:benchmark/dsp_transfer/{file}"], cwd=ROOT
        )
        require(snapshot == (ROOT / file).read_bytes(), f"freeze drift in {file}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["predict", "evaluate", "check"])
    parser.add_argument(
        "--freeze", help="Full pre-evaluation Git revision for evaluate"
    )
    args = parser.parse_args()
    if args.mode == "predict":
        record("four.csv", render(measure(4)), True)
    four = read_rows("four.csv")
    record("picks.csv", render(choices(four)), args.mode == "predict")
    if args.mode == "predict":
        return
    if args.mode == "evaluate":
        confirm_revision(args.freeze or "")
        record("six.csv", render(measure(6)), True)
    six = read_rows("six.csv")
    rows, pairs = score(four, six)
    record("scores.csv", render(rows), args.mode == "evaluate")
    record("pairs.csv", render(pairs), args.mode == "evaluate")
    report(rows, pairs)


if __name__ == "__main__":
    main()
